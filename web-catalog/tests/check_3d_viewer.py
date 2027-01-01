#!/usr/bin/env python3
"""Real browser regression for 3D controls, local provenance, cache and cleanup.
Only requests to loopback are allowed. Does not publish or upload CAD files."""
import argparse, base64, hashlib, io, json, os, sys
from pathlib import Path
from PIL import Image,ImageChops
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from model_previews import serve,executable
INIT="""let activeWorkers=0,endedWorkers=0;const Native=window.Worker;
window.Worker=class extends Native {constructor(...a){super(...a);activeWorkers++;this.ended=false;}terminate(){if(!this.ended){activeWorkers--;endedWorkers++;this.ended=true;}return super.terminate();}};
window.life=()=>({activeWorkers,endedWorkers});
"""
def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--dist',type=Path,default=ROOT/'dist');a.add_argument('--report',type=Path);args=a.parse_args();d=args.dist.resolve()
 j=json.loads((d/'data/models.json').read_bytes());c=json.loads((d/'data/catalog.json').read_bytes());f=next(x['footprintId'] for x in c['cards'] if 'U0010' in x['entryIds']);m=j['footprints'][f];m2=next(x for x in j['footprints'].values() if x['ref']=='USB4216-03-A_GCT')
 rep={'checks':{},'case':m['ref']};checks=rep['checks'];external=[];requests=[]
 with serve(d) as origin,sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=executable(pw),args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
  ctx=b.new_context(viewport={'width':520,'height':430});ctx.add_init_script(INIT);p=ctx.new_page()
  def route(rt):
   u=rt.request.url;requests.append(u)
   if not u.startswith(origin+'/'):external.append(u);rt.abort();return
   if '/bad-source.step' in u:
    rt.fulfill(status=200,content_type='application/octet-stream',body=b'X'*m2['models'][0]['byteLength']);return
   rt.continue_()
  ctx.route('**/*',route);p.goto(origin+'/__preview__.html');p.wait_for_function("typeof draw==='function'")
  p.evaluate("""async()=>{const {mountViewer}=await import('./viewer3d.js');window.launch=(m,opts={})=>mountViewer(document.querySelector('#scene'),m,null,{assetBase:document.baseURI,...opts});}""")
  # Opening the test page imports the viewer JS, but document load alone must never fetch models or wasm.
  assert not any('.wasm' in u or '.step.gz' in u for u in requests);checks['No STEP/wasm before explicit mount']=True
  stats=p.evaluate("async m=>{window.ctrl=await launch(m);return ctrl.stats}",m)
  assert stats['stepCount']==1 and stats['triangles']>100;rep['triangles']=stats['triangles']
  assert p.evaluate("life().activeWorkers")==0
  checks['Exact source parsed by worker and worker released']=True
  shot=p.locator('canvas').screenshot();canvas=p.locator('canvas');canvas.focus();p.keyboard.press('ArrowRight');p.wait_for_timeout(50);changed=canvas.screenshot()
  assert shot!=changed;checks['Keyboard rotates actual rendered pixels']=True
  before=canvas.screenshot();board=p.get_by_role('button',name='Показать или скрыть демонстрационную плату');board.click();assert board.get_attribute('aria-pressed')=='false'
  assert before!=canvas.screenshot();checks['Board toggle changes visible geometry']=True
  p.evaluate('ctrl.dispose()');assert p.locator('canvas').count()==0 and p.evaluate('life().activeWorkers')==0;checks['Dispose frees canvas and workers']=True
  n=len([u for u in requests if '.step.gz' in u]);p.evaluate("async m=>{window.ctrl=await launch(m);ctrl.dispose()}",m)
  assert len([u for u in requests if '.step.gz' in u])==n;checks['Same immutable STEP not refetched']=True
  bad=json.loads(json.dumps(m2));bad['models'][0]['localUrl']='bad-source.step'
  result=p.evaluate("async m=>{try{await launch(m);return 'incorrect success'}catch(e){return String(e.message)}}",bad)
  assert 'SHA-256' in result and p.evaluate('life().activeWorkers')==0 and p.locator('canvas').count()==0,(result,p.evaluate('life()'))
  checks['Wrong SHA refuses model, releases worker and canvas']=True
  result=p.evaluate("async m=>{const ctl=new AbortController();const promise=launch(m,{signal:ctl.signal});ctl.abort();try{await promise;return 'incorrect success'}catch(e){return e.name}}",m2)
  assert result=='AbortError' and p.evaluate('life().activeWorkers')==0 and p.locator('canvas').count()==0
  checks['Abort in-flight mount releases all resources']=True
  p.evaluate("async m=>{window.ctrl=await launch(m);ctrl.dispose()}",m2)
  checks['Fresh retry after abort passes']=True
  ctx.close();b.close()
 assert not external;checks['No external requests']=True
 if args.report:args.report.write_text(json.dumps(rep,indent=2,ensure_ascii=False)+'\n')
 print(json.dumps(rep,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
