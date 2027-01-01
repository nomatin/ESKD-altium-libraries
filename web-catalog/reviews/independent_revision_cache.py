#!/usr/bin/env python3
"""A benign two-build local HTTP fixture: can a fresh detail page show new art
while the browser legitimately retains v1 assets? Playwright routing is deliberately
not installed: Chromium disables HTTP caching when route interception is enabled.
No GitHub push, origin changes, library writes, or remote requests."""
import argparse,functools,json,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,unquote
from playwright.sync_api import sync_playwright
def test(root,chrome,renderer_only=False):
    c=json.loads((root/'data/catalog.json').read_text());g=json.loads((root/'data/graphics.json').read_text());e=next(x for x in c['entries'] if x['id']=='VD0025');cr=next(x for x in c['cards'] if x['id']==e['cardId']);f=g['footprints'][cr['footprintId']]
    target=f['svg'];version=c['build']['commit'];artOrigin=g['sourceHashes'][f['library']];art_digest=g.get('assetVersion') or g.get('build',{}).get('assetVersion')
    if renderer_only:assert art_digest, 'Renderer-only fixture requires build-generated media digest'
    state={'gen':1,'hits':[]}
    import mimetypes
    class S(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            path=urlsplit(self.path);raw=unquote(path.path)
            if raw=='/ESKD-altium-libraries/':name='index.html'
            elif raw.startswith('/ESKD-altium-libraries/'):name=raw[len('/ESKD-altium-libraries/'):]
            else:self.send_error(404);return
            p=(root/name).resolve()
            if not p.is_relative_to(root) or not p.is_file():self.send_error(404);return
            data=p.read_bytes()
            if name.startswith('data/') and name.endswith('.json'):
                if renderer_only and name=='data/graphics.json':data=data.replace(art_digest.encode(),(str(state['gen'])*64).encode())
                if not renderer_only:data=data.replace(version.encode(),(str(state['gen'])*40).encode()).replace(artOrigin.encode(),(str(state['gen'])*64).encode())
            if name==target:
                state['hits'].append({'generationOnServer':state['gen'],'query':path.query})
                # Keep the original SVG geometry intact; only add nonvisual SVG
                # metadata for validation of which revision's bytes were shown.
                data=data.replace(b'</svg>',f'<desc>QA REV {state["gen"]}</desc></svg>'.encode())
            self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(name)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','public, max-age=6000' if name.startswith('assets/') else 'no-store')
            self.end_headers();self.wfile.write(data)
    serv=ThreadingHTTPServer(('127.0.0.1',0),S);t=threading.Thread(target=serv.serve_forever,daemon=True);t.start();org=f'http://127.0.0.1:{serv.server_port}';observed=[];external=[]
    try:
        with sync_playwright() as pw:
            br=pw.chromium.launch(executable_path=str(chrome),args=['--no-sandbox','--disable-dev-shm-usage']);ctx=br.new_context()
            for gen in (1,2):
                state['gen']=gen;p=ctx.new_page();p.on('request',lambda r:external.append(r.url) if not r.url.startswith(org+'/') else None)
                p.goto(org+'/ESKD-altium-libraries/#/component/VD0025?tab=footprint');v=p.locator('.footprint-view svg desc').filter(has_text='QA REV');v.wait_for(state='attached');observed.append(v.text_content());p.close()
            ctx.close();br.close()
    finally:serv.shutdown();serv.server_close();t.join()
    assert not external
    return {'verification':'real Chromium HTTP cache keeps v1 SVG for 6000 seconds; next fresh document receives v2 manifests','displayedSourceGeneration':observed,'changed':'renderer-media digest only' if renderer_only else 'source revision','realArtworkRequests':state['hits'],'passed':observed==['QA REV 1','QA REV 2'],'limits':'Synthetic revision labels only in isolated loopback fixture; source drawing data never modified on disk.'}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--out',type=Path,required=True);a.add_argument('--chromium',type=Path,required=True);a.add_argument('--renderer-only',action='store_true');x=a.parse_args();d=test(x.out.resolve(),x.chromium,x.renderer_only);print(json.dumps(d,indent=2));raise SystemExit(not d['passed'])
