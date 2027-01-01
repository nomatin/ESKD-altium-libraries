#!/usr/bin/env python3
"""Regenerate actual PNG/WebP preview on source/model/viewer change.
Headless Chromium loads EXACTLY the same WW/wasm/geometry as the site. No CDN,
third-party rendering service or network upload. Content-addressed preview
cache makes a repeated push cheap without stale model placement/artwork."""
import argparse, concurrent.futures, contextlib, functools, gzip, hashlib, io, json, os, shutil, socket, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from PIL import Image, __version__ as PILLOW_VERSION
from importlib.metadata import version
from playwright.sync_api import sync_playwright
from prepare_viewer import stage, HERE
PAGE=b"""<!doctype html><meta charset="utf-8"><style>*{box-sizing:border-box}html,body,#scene{margin:0;width:100%;height:100%;overflow:hidden}body{background:transparent}</style><div id="scene"></div><script type=module>
import {mountViewer} from './viewer3d.js';
let controller;
window.draw=async function(model){
 if(controller){controller.dispose();controller=null;}
 controller=await mountViewer(document.querySelector('#scene'),model,null,{assetBase:document.baseURI,capture:true,pixelRatio:1});
 controller.render();
 return {image:controller.canvas.toDataURL('image/png'),stats:controller.stats};
};
</script>"""
class Server(ThreadingHTTPServer):
    daemon_threads=True
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        if self.path.split('?')[0]=='/__preview__.html':
            self.send_response(200);self.send_header('Content-type','text/html; charset=utf-8');self.send_header('Content-length',str(len(PAGE)));self.end_headers();self.wfile.write(PAGE)
        else:
            try:super().do_GET()
            except (BrokenPipeError,ConnectionResetError): pass
@contextlib.contextmanager
def serve(out):
    srv=Server(('127.0.0.1',0),functools.partial(Handler,directory=str(out)))
    t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
    try:yield f'http://127.0.0.1:{srv.server_port}'
    finally:srv.shutdown();srv.server_close();t.join()

def executable(w):
    explicit=os.environ.get('CHROMIUM_BIN')
    if explicit:return explicit
    # Prefer installed Playwright's own browser; only valid executables thereafter.
    if Path(w.chromium.executable_path).is_file():return w.chromium.executable_path
    for p in (shutil.which('google-chrome'),'/usr/lib/chromium/chromium',shutil.which('chromium-headless-shell')):
        if p and Path(p).is_file():return p
    raise RuntimeError('Chromium unavailable: install playwright chromium or set CHROMIUM_BIN')

def atomic_bytes(dest, data):
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='.preview-',delete=False) as t:
        t.write(data);tmp=t.name
    os.replace(tmp,dest)
def valid_cache(image_path, width,height):
    try:
        stats=json.loads(image_path.with_suffix('.json').read_bytes())
        if stats.get('status')=='unsupported' or stats.get('dimensions')!=[width,height]:return False
        raw=image_path.read_bytes()
        if len(raw)!=stats['bytes'] or hashlib.sha256(raw).hexdigest()!=stats['sha256']:return False
        # Lossless integrity and decodability, rather than file existence alone.
        with Image.open(io.BytesIO(raw)) as im:
            if im.size!=(width,height) or im.format!='WEBP':return False
            im.load()
        return True
    except (OSError,ValueError,TypeError,KeyError):return False
def one_batch(batch,origin,width,height,outdir):
    import base64
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=executable(pw),args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        page=browser.new_page(viewport={'width':width,'height':height})
        # Fail closed: rendering only gets the site on our own ephemeral loopback port.
        page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
        def cc(m):
            if m.type in ('error','warning') and 'CONTEXT_LOST_WEBGL' not in m.text:print('viewer:',m.text[:200],file=sys.stderr,flush=True)
        page.on('console',cc);page.set_default_timeout(120000)
        page.goto(origin+'/__preview__.html');page.wait_for_function('typeof window.draw==="function"')
        for fid,mod,dst in batch:
            try:
                pair=page.evaluate('m=>window.draw(m)',mod);dat=base64.b64decode(pair['image'].split(',',1)[1])
                im=Image.open(io.BytesIO(dat)).convert('RGBA');alpha=im.getchannel('A');bbox=alpha.getbbox()
                if not bbox or (bbox[2]-bbox[0])*(bbox[3]-bbox[1]) < width*height*.035:raise ValueError('Blank or tiny raster')
                # The full 3D bounding cube is used for camera fit. Empty corners of
                # that cube can leave unequal margins: centre the actual silhouette,
                # retaining the real scale and all component-to-board placement.
                dx=round((width-bbox[2]-bbox[0])/2);dy=round((height-bbox[3]-bbox[1])/2)
                if dx or dy:
                    centered=Image.new('RGBA',im.size);centered.paste(im.crop(bbox),(bbox[0]+dx,bbox[1]+dy));im=centered
                    bbox=(bbox[0]+dx,bbox[1]+dy,bbox[2]+dx,bbox[3]+dy)
                encoded=io.BytesIO();im.save(encoded,'WEBP',method=4,quality=87);raw=encoded.getvalue()
                stats={**pair['stats'],'visiblePxBounds':bbox,'dimensions':[width,height],
                       'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
                atomic_bytes(dst,raw)
                # Receipt LAST: a torn write cannot masquerade as a valid cached render.
                atomic_bytes(dst.with_suffix('.json'),json.dumps(stats).encode())
                shutil.copy2(dst,outdir/(fid+'.webp'))
            except Exception as e:
                msg=str(e)
                # A known unreadable CAD file must not erase the other footprints.
                # Environment, HTTP and integrity errors are build failures: do not
                # label them bogus missing library models. Only file-specific OCCT
                # shape/read issues become 'unsupported'.
                expected=next((msg.splitlines()[0][0:320] for phrase in
                    ('OCCT не смог прочитать поверхности STEP','В STEP нет отображаемых треугольников','Некорректная геометрия STEP')
                    if phrase in msg),None)
                if expected and mod.get('models'):
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    atomic_bytes(dst.with_suffix('.json'),json.dumps({'status':'unsupported','reason':expected},ensure_ascii=False).encode())
                    continue
                raise RuntimeError(f"3D preview failed for {fid} ({mod['ref']}): {e}") from e
        browser.close()
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--out',required=True,type=Path);a.add_argument('--cache',required=True,type=Path);a.add_argument('--jobs',type=int,default=2);a.add_argument('--only',nargs='*',help='Developer subset: no final completeness claim');a.add_argument('--width',type=int,default=592);a.add_argument('--height',type=int,default=400);args=a.parse_args()
    out,cache=args.out.resolve(),args.cache.resolve();dest=out/'data/models.json';data=json.loads(dest.read_bytes())
    # Copy the independent viewer slice here; root copies remaining UI after generators.
    stage(out)
    for n in ('viewer3d.js','step-worker.js'):shutil.copy2(HERE/'frontend'/n,out/n)
    if os.environ.get('CHROMIUM_BIN'): chrom=os.environ['CHROMIUM_BIN']
    else:
        with sync_playwright() as pw: chrom=executable(pw)
    import subprocess
    browserVersion=subprocess.check_output([chrom,'--version'],text=True,stderr=subprocess.STDOUT).strip()
    key=hashlib.sha256()
    for f in [Path(__file__),HERE/'tools/prepare_viewer.py',HERE/'tools/viewer-deps/package-lock.json',out/'viewer3d.js',out/'step-worker.js']:key.update(f.read_bytes())
    key.update(f'{args.width},{args.height},{browserVersion},{PILLOW_VERSION},{version("playwright")}'.encode())
    previewCache=cache/'previews'/key.hexdigest()[:20];outdir=out/'assets/previews';outdir.mkdir(parents=True,exist_ok=True)
    jobs=[];todo=[]
    for fid,mod in data['footprints'].items():
        if args.only and fid not in args.only and mod['ref'] not in args.only:continue
        modelSignature={'models':[{k:m.get(k) for k in ('sha256','transform')} for m in mod['models']], 'nativeBodies':mod.get('nativeBodies',[])}
        sig=hashlib.sha256(json.dumps(modelSignature,sort_keys=True).encode()+b'\0'+(out/mod['board']['url']).read_bytes()).hexdigest()
        target=previewCache/(sig+'.webp');todo.append((fid,target))
        if valid_cache(target,args.width,args.height):shutil.copy2(target,outdir/(fid+'.webp'))
        else:jobs.append((fid,mod,target))
    print(f'3D previews: {len(jobs)} to render / {len(todo)} requested',flush=True)
    if jobs:
        with serve(out) as org,concurrent.futures.ThreadPoolExecutor(max(1,args.jobs)) as pool:
            fut=[pool.submit(one_batch,jobs[i::args.jobs],org,args.width,args.height,outdir) for i in range(min(args.jobs,len(jobs)))]
            for f in fut:f.result()
    # Read again to avoid clobbering independently completed BRep checks during an initial parallel run.
    data=json.loads(dest.read_bytes())
    for fid,target in todo:
        rec=data['footprints'][fid];info=json.loads(target.with_suffix('.json').read_bytes())
        if info.get('status')=='unsupported':
            rec['status']='unsupported';rec['previewStatus']='unsupported';rec['previewError']=info['reason'];rec['reason']='Исходный STEP присутствует, но OCCT не смог построить геометрию.';rec.pop('preview',None);rec.pop('previewMeta',None)
        else:
            rec['preview']='assets/previews/'+fid+'.webp';rec['previewStatus']='ready';rec['previewMeta']=info
    data['build']['previewRenderer']={'method':'actual browser WebGL/occt-import-js and decoded PcbLib footprint, offline','size':[args.width,args.height],'browser':browserVersion,'playwright':version('playwright'),'pillow':PILLOW_VERSION,'rendered':sum('preview' in e for e in data['footprints'].values())}
    dest.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False));print('3D preview raster verification complete',len(todo),flush=True)
if __name__=='__main__':main()
