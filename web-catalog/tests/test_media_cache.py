#!/usr/bin/env python3
"""Real HTTP immutable cache regression across two local builds and renderer-only update.
The server serves the exact real library assets; the fixture only changes non-visual
markers and alternates real previews in memory. It never writes to the source catalog.
Routing interception is deliberately disabled because it turns Chromium caching off.
"""
import argparse, gzip, hashlib, json, mimetypes, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote, parse_qs
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--browser',required=True);a.add_argument('--dist',type=Path,default=ROOT/'dist');opts=a.parse_args();root=opts.dist.resolve()
 if not root.is_dir():raise RuntimeError('No real test catalog')
 raw={n:json.loads((root/'data'/n).read_text()) for n in ('catalog.json','graphics.json','models.json')}
 c,g,m=[raw[n] for n in ('catalog.json','graphics.json','models.json')]
 ent=next(e for e in c['entries'] if e['id']=='C0003');card=next(k for k in c['cards'] if k['id']==ent['cardId']);f=g['footprints'][card['footprintId']];s=g['symbols'][card['eskdSymbolId']];m1=m['footprints'][card['footprintId']]
 oldCommit=c['build']['commit']
 fpSvg=f['svg'];schSvg=s['views'][0]['svg'];fpPreview=f['preview'];schPreview=s['preview'];modelPreview=m1['preview'];board=m1['board']['url'];step=m1['models'][0]['localUrl']
 target=(fpSvg,schSvg,fpPreview,schPreview,modelPreview,board,step)
 originalBoard=gzip.decompress((root/board).read_bytes());boardData=json.loads(originalBoard)
 # Two different real previews with the same format (WebP) exercise image-cache keys.
 alt={}
 for k,mapping in ((fpPreview,g['footprints']),(schPreview,g['symbols']),(modelPreview,m['footprints'])):
  alt[k]=next(v['preview'] for v in mapping.values() if v.get('preview') and v['preview']!=k and Path(v['preview']).suffix==Path(k).suffix)
 state={'build':1,'hits':[]}
 commit=lambda n:oldCommit if n==1 else 'a'*40
 digest=lambda n:hashlib.sha256(f'isolated-cache-fixture:{n}'.encode()).hexdigest()
 blob=lambda n:originalBoard if n==1 else json.dumps({**boardData,'qaGeneration':n},separators=(',',':'),ensure_ascii=False).encode()
 class Server(BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def do_GET(self):
   u=urlsplit(self.path);req=unquote(u.path);prefix='/ESKD-altium-libraries/'
   if not req.startswith(prefix):self.send_error(404);return
   rel=req[len(prefix):] or 'index.html';path=(root/rel).resolve()
   if not path.is_relative_to(root) or not path.is_file():self.send_error(404);return
   n=state['build'];data=path.read_bytes()
   if rel.startswith('data/'):
    if rel.endswith('.json'):
     data=data.replace(oldCommit.encode(),commit(n).encode())
     if rel in ('data/graphics.json','data/models.json'):
      meta=json.loads(data)
      meta['assetVersion']=digest(n)
      if rel.endswith('models.json'):
       b=meta['footprints'][card['footprintId']]['board'];b.update(sha256=hashlib.sha256(blob(n)).hexdigest(),byteLength=len(blob(n)))
      data=json.dumps(meta,ensure_ascii=False).encode()
   if rel==fpSvg or rel==schSvg:data=data.replace(b'</svg>',f'<desc>QA REV {n}</desc></svg>'.encode())
   if n>1 and rel in alt:data=(root/alt[rel]).read_bytes()
   if rel==board:data=gzip.compress(blob(n))
   if rel in target:
    state['hits'].append({'generation':n,'name':rel,'query':u.query,'sha':hashlib.sha256(data).hexdigest()})
   self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(rel)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','public,max-age=6000,immutable' if rel.startswith('assets/') else 'no-store');self.end_headers();self.wfile.write(data)
 svr=ThreadingHTTPServer(('127.0.0.1',0),Server);t=threading.Thread(target=svr.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{svr.server_port}/ESKD-altium-libraries/'
 results=[];errors=[];external=[]
 try:
  with sync_playwright() as pw:
   br=pw.chromium.launch(executable_path=opts.browser,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
   ctx=br.new_context(viewport={'width':1440,'height':900})
   for n in (1,2,3): # build 3 keeps build 2's library SHA; only renderer/artwork differs.
    state['build']=n;p=ctx.new_page();p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:external.append(r.url) if not r.url.startswith((url,'data:','about:','blob:')) else None)
    def goto(s):p.goto(url+'#/'+s,wait_until='domcontentloaded')
    def image(rel):
     tag=p.locator('img[src*="'+rel+'"]').first
     tag.wait_for();tag.evaluate('el=>el.decode()');return tag.get_attribute('src')
    goto('all?q='+ent['id']);img=[image(schPreview),image(fpPreview)]
    assert all(commit(n) in k and digest(n) in k for k in img)
    goto('component/'+ent['id']);p.locator('.symbol-pair .drawing-stage svg desc').first.wait_for(state='attached');assert p.locator('.symbol-pair .drawing-stage svg desc').first.text_content()==f'QA REV {n}'
    p.get_by_role('link',name='Футпринт',exact=True).click();nd=p.locator('.footprint-view svg desc');nd.wait_for(state='attached');assert nd.text_content()==f'QA REV {n}'
    p.get_by_role('link',name='3D-модель',exact=True).click();poster=image(modelPreview);assert commit(n) in poster and digest(n) in poster
    link=p.locator('.file-download').first.get_attribute('href');assert '?' not in link # never version STEP.
    p.get_by_role('button',name='Открыть 3D',exact=True).click();p.wait_for_selector('.step-viewer[data-state=ready]',timeout=90000)
    results.append({'build':n,'librarySHA':commit(n),'assetDigest':digest(n),'2DImageUrls':img,'3DPosterUrl':poster})
    p.close()
   ctx.close();br.close()
 finally:svr.shutdown();svr.server_close();t.join()
 assert not errors,errors;assert not external,external
 for n in (1,2,3):
  for rel in (fpSvg,schSvg,fpPreview,schPreview,modelPreview,board):
   match=[h for h in state['hits'] if h['generation']==n and h['name']==rel]
   assert match,(n,rel,'cached stale bytes')
   for h in match:assert parse_qs(h['query']).get('v'),h
 assert all(not h['query'] for h in state['hits'] if h['name']==step)
 print(json.dumps({'pass':True,'builds':results,'sameOriginOnly':True,'assetRequests':state['hits'],'browser':'Chromium, real cache + 3D WebGL','note':'Test-only metadata/preview alternatives in in-memory HTTP fixture; source assets not edited.'},indent=2,ensure_ascii=False))
if __name__=='__main__':main()
