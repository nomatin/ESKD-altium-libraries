#!/usr/bin/env python3
"""Benign fault tests using deliberately stale manifest data and HTTP failures.
Only local snapshot files are served; mocks are never written into site data."""
import argparse,contextlib,functools,hashlib,io,json,re,threading,time
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
def run(root,chrome):
    pref='/ESKD-altium-libraries/';site=root/pref.strip('/'); catalog=json.loads((site/'data/catalog.json').read_text())
    models=json.loads((site/'data/models.json').read_text());es=catalog['entries']; cards={c['id']:c for c in catalog['cards']}
    mfor=lambda e: models['footprints'][cards[e['cardId']]['footprintId']]
    esource=next(e for e in es if any(m['source']['kind']=='embedded-step' for m in mfor(e)['models'])); e=esource['id']; model=mfor(esource)['models'][0];req=[];results={};errors=[]
    class Server(ThreadingHTTPServer):daemon_threads=True
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            path=urlsplit(self.path).path
            req.append(path)
            try:
                if self.server.fault=='delay-graphics' and path.endswith('/graphics.json'):
                    self.server.hold.wait(8)
                if self.server.fault=='stale-graphics' and path.endswith('/graphics.json'):
                    j=json.loads((site/'data/graphics.json').read_text());j['sourceCommit']='0000000000000000000000000000000000000000';return self.sendjson(j)
                if self.server.fault=='stale-shard' and '/data/details/' in path:
                    j=json.loads(Path(self.translate_path(path)).read_text());j['commit']='0000000000000000000000000000000000000000';return self.sendjson(j)
                if self.server.fault=='missing-models' and path.endswith('/models.json'):
                    return self.send_error(404)
                if self.server.fault=='missing-step' and path.endswith('.step.gz'):
                    return self.send_error(404)
                if self.server.fault=='corrupt-step' and path.endswith('.step.gz'):
                    # Short and benign: truncate an already compressed source; do not generate binary payloads.
                    self.send_response(200);self.send_header('Content-type','application/octet-stream');self.send_header('Content-Length','5');self.end_headers();self.wfile.write(b'stale');return
                return super().do_GET()
            except (BrokenPipeError,ConnectionResetError):return
        def sendjson(self,j):
            content=json.dumps(j,ensure_ascii=False).encode()
            self.send_response(200);self.send_header('Content-type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content)
    server=Server(('127.0.0.1',0),functools.partial(Handler,directory=str(root.resolve())));server.hold=threading.Event();server.fault='';thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base='http://127.0.0.1:'+str(server.server_port)+pref
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(chrome),args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            def test(name,fault,fn):
                ctx=browser.new_context(viewport={'width':1180,'height':855});ctx.set_default_timeout(10_000);p=ctx.new_page();server.fault=fault
                ctx.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).netloc==urlsplit(base).netloc else route.abort())
                p.on('pageerror',lambda e: errors.append(str(e)))
                try:fn(p);results[name]='pass'
                except Exception as x:results[name]='FAIL: '+(str(x).strip() or type(x).__name__)[:280]
                finally:server.hold.set();ctx.close()
            def delayed(p):
                server.hold.clear();p.goto(base+'#/all',wait_until='domcontentloaded');p.locator('article.part-card').first.wait_for(timeout=4000)
                assert not server.hold.is_set();p.locator('#q').focus();p.locator('#q').fill('VD0025');p.get_by_role('link',name=re.compile('BAT54A')).first.wait_for(timeout=4000)
                server.hold.set();p.locator('article.part-card img').first.wait_for();assert p.locator('#q').input_value()=='VD0025'
            test('Search continues while graphics hangs, focus and query survive', 'delay-graphics', delayed)
            def stale(p):
                p.goto(base+'#/component/VD0025');p.get_by_text(re.compile('Манифест другой ревизии')).wait_for();assert p.locator('.drawing-stage').count()==0
                assert p.locator('.properties').inner_text();p.get_by_role('link',name='3D-модель',exact=True).click();p.get_by_role('button',name='Открыть 3D',exact=True).wait_for()
            test('Mismatched geometry revision refuses only stale drawing, not other detail', 'stale-graphics', stale)
            def shard(p):
                p.goto(base+'#/component/VD0025');p.get_by_text(re.compile('Полная запись недоступна')).wait_for();p.locator('.symbol-pair svg[role=img]').first.wait_for();assert not p.locator('.properties').get_by_role('button',name='IEC').count()
            test('Stale detail payload falls back to explicitly labeled index fields', 'stale-shard',shard)
            def manifest404(p):
                p.goto(base+'#/component/VD0025?tab=3d');p.get_by_text(re.compile('Манифест не входит')).wait_for();p.get_by_role('link',name='УГО',exact=True).click();p.locator('.symbol-pair svg[role=img]').first.wait_for()
            test('Missing model manifest leaves other views available','missing-models',manifest404)
            def split(p):
                p.goto(base+'#/component/'+e+'?tab=3d');src=p.locator('.model-pane a.file-download');src.wait_for()
                assert urlsplit(src.get_attribute('href')).path.endswith('/catalog-assets/'+model['sha256']+'.step.gz');assert '.gz' in src.inner_text()
                p.get_by_role('button',name='Открыть 3D',exact=True).click();p.locator('.step-viewer[data-state=ready]').wait_for(timeout=80000)
                assert not (site/'assets/models').exists(),'payload leaked inside Pages root'
            test('Split Pages (no STEP content) loads the separate store and source link','',split)
            def failed(p):
                p.goto(base+'#/component/'+e+'?tab=3d');p.get_by_role('button',name='Открыть 3D',exact=True).click();p.locator('.model-pane .inline-warning').wait_for();assert not p.locator('.step-viewer[data-state=ready]').count();assert p.locator('.file-download').first.is_visible()
                server.fault='';p.get_by_role('button',name='Открыть 3D',exact=True).click();p.locator('.step-viewer[data-state=ready]').wait_for(timeout=80000)
            test('Unavailable STEP is not rendered as success; user can retry','missing-step',failed)
            test('Corrupt short STEP rejected without compromising other views; retry works','corrupt-step',failed)
            def nogl(p):
                p.add_init_script("const old=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(t,...a){return t==='webgl2'?null:old.call(this,t,...a)}")
                p.goto(base+'#/component/'+e+'?tab=3d');p.get_by_role('button',name='Открыть 3D',exact=True).click();p.get_by_text(re.compile('WebGL 2 недоступен')).wait_for();assert p.locator('.file-download').is_visible()
            test('WebGL2 absent retains the original download/fallback','',nogl)
            browser.close()
    finally:server.hold.set();server.shutdown();server.server_close();thread.join()
    return {'scenarios':results,'embeddedOnlyTest':e,'pageErrors':errors,'failures':sum(v!='pass' for v in results.values())+len(errors)}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--split',type=Path,required=True);a.add_argument('--chromium',type=Path,required=True);args=a.parse_args();res=run(args.split,args.chromium);print(json.dumps(res,ensure_ascii=False,indent=2));raise SystemExit(bool(res['failures']))
