#!/usr/bin/env python3
"""Compare in-browser rendering of every source-generated SVG with the interactive
sanitized renderer's output, at a common viewport. No external fonts or network.
This measures client display parity, not native Altium layout accuracy."""
import argparse,contextlib,functools,json,threading,sys
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright
def run(site,chrome):
    graph=json.loads((site/'data/graphics.json').read_text())
    refs=[]
    for sid,v in graph['symbols'].items():
        for w in v['views']:refs.append({'id':sid+':'+str(w['part'])+':'+str(w['mode']),'svg':w['svg'],'name':v['ref'],'layers':[]})
    for fid,v in graph['footprints'].items():
        refs.append({'id':fid,'svg':v['svg'],'name':v['ref'],'layers':v['layers']})
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            if self.path=='/qa-probe.html':
                b=b'<!doctype html><meta charset=utf-8><title>QA only</title><body><main id="qa"></main>';self.send_response(200);self.send_header('Content-type','text/html');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            return super().do_GET()
    server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(site.resolve())));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}';totals={'exact':0,'onlySmallRGBChanges':0,'under0_01pct':0};fail=[];worst=0;worst_max=0;worst_item=None
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=str(chrome),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page();p.goto(base+'/qa-probe.html')
            p.evaluate("""async() => {
                const {svgPanel}=await import('./svg-view.js'),root=document.querySelector('#qa'),W=460,H=280,ns='http://www.w3.org/2000/svg';const canvas=new OffscreenCanvas(W,H),ctx=canvas.getContext('2d',{willReadFrequently:true});
                async function pixels(svg) {
                  const n=svg.cloneNode(true);n.setAttribute('width',W);n.setAttribute('height',H); n.setAttribute('preserveAspectRatio','xMidYMid meet');
                  const text=new XMLSerializer().serializeToString(n),u=URL.createObjectURL(new Blob([text],{type:'image/svg+xml;charset=utf-8'}));
                  try {const im=new Image();im.src=u;await im.decode();ctx.fillStyle='white';ctx.fillRect(0,0,W,H);ctx.drawImage(im,0,0,W,H);return ctx.getImageData(0,0,W,H).data;}finally{URL.revokeObjectURL(u)}
                }
                async function one({id,svg,name,layers}) {
                  const resp=await fetch(svg);const raw=new DOMParser().parseFromString(await resp.text(),'image/svg+xml').documentElement;
                  const ctrl=svgPanel(svg,{label:name,layers});root.replaceChildren(ctrl.node);
                  const dest=await new Promise((ok,fail)=>{const wait=()=>root.querySelector('.drawing-stage > svg');if(wait())return ok(wait());const timeout=setTimeout(()=>{ob.disconnect();fail(Error('drawing timeout'))},4000);const ob=new MutationObserver(()=>{if(wait()){clearTimeout(timeout);ob.disconnect();ok(wait());}});ob.observe(root,{childList:true,subtree:true});});
                  const a=await pixels(raw),bb=await pixels(dest);let n=0,s=0,ink=0,peak=0;for(let i=0;i<a.length;i+=4){if(Math.min(a[i],a[i+1],a[i+2])<248)ink++;const d=Math.max(Math.abs(a[i]-bb[i]),Math.abs(a[i+1]-bb[i+1]),Math.abs(a[i+2]-bb[i+2]));if(d>4)n++;s+=d;peak=Math.max(peak,d);}
                  ctrl.dispose();root.replaceChildren();return {id,name,diff:n,mean:s/(W*H),ink,peak};
                } window.checkBatch=async rows=>{const out=[];for(const row of rows)out.push(await one(row));return out};
            }""")
            for i in range(0,len(refs),16):
                for v in p.evaluate('xs=>checkBatch(xs)',refs[i:i+16]):
                    if v['ink']==0:fail.append([v['id'],v['name'],'blank at inspection scale'])
                    n=v['diff'];worst=max(worst,n);worst_max=max(worst_max,v['peak'])
                    if n>=worst:worst_item=v
                    if v['peak']==0:totals['exact']+=1
                    elif n==0:totals['onlySmallRGBChanges']+=1
                    elif n/(460*280)<.0001:totals['under0_01pct']+=1
                    else:fail.append([v['id'],v['name'],n,v['mean']])
            b.close()
    finally:server.shutdown();server.server_close();thread.join()
    return {'verification':'raw SVG vs actual interactive SVG renderer at 460x280; compare all 493 UGO source views and 444 layered footprints','checkedViews':len(refs),'pixelDeltaIgnoreAtOrBelow':4,'counts':totals,'maxObservedRGBDelta':worst_max,'largestPixelCountChange':worst,'worst':worst_item,'failures':fail}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--out',type=Path,required=True);a.add_argument('--chromium',type=Path,required=True);p=a.parse_args();res=run(p.out,p.chromium);print(json.dumps(res,ensure_ascii=False,indent=2));sys.exit(bool(res['failures']))
