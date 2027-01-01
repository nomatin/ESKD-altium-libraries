#!/usr/bin/env python3
"""Exercise both production source routes without contacting or deploying a host.
Chromium requests actual model URLs. An isolated transport serves raw GitHub
requests from the pinned local Git blob, and the .invalid HTTPS asset origin
from the actual emitted bytes, with CORS headers."""
import argparse,collections,functools,gzip,hashlib,json,subprocess,threading
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,unquote
from playwright.sync_api import sync_playwright
def test(repo,r,chrome):
    w=r/'ESKD-altium-libraries';s=r/'catalog-assets';c=json.loads((w/'data/catalog.json').read_text());m=json.loads((w/'data/models.json').read_text())
    cards={x['id']:x for x in c['cards']};revision=c['build']['commit'];gh='https://raw.githubusercontent.com/'+c['build']['repository']+'/'+revision+'/'
    kinds=collections.defaultdict(dict);urls={}
    for e in c['entries']:
        f=m['footprints'][cards[e['cardId']]['footprintId']]
        for x in f['models']:
            h=x['sha256'];src=x['source'];kind=src['kind']
            if kind=='repository-step':
                assert 'localUrl' not in x and x['url'].startswith(gh) and not (s/(h+'.step.gz')).exists()
                payload=subprocess.check_output(['git','-C',str(repo),'show',revision+':'+src['repositoryPath']]) if h not in kinds[kind] else None
                if payload is not None:assert hashlib.sha256(payload).hexdigest()==h
                u=x['url']; physical=src['repositoryPath']
            else:
                u=x['localUrl'];physical=h+'.step.gz'; assert urlsplit(u).hostname=='catalog-assets.invalid' and unquote(urlsplit(u).path).split('/')[-1]==physical and (s/physical).is_file()
                if h not in kinds[kind]:assert hashlib.sha256(gzip.decompress((s/physical).read_bytes())).hexdigest()==h
            kinds[kind].setdefault(h,(e['id'],u,x['byteLength']));urls[u]=(kind,physical)
    assert not list(w.rglob('*.step')) and not list(w.rglob('*.step.gz')) and set(kinds)=={'repository-step','embedded-step'}
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self,*a):pass
    serv=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(r)));t=threading.Thread(target=serv.serve_forever,daemon=True);t.start();org=f'http://127.0.0.1:{serv.server_port}';requests=[];unexpected=[];js=[];examples={}
    try:
        with sync_playwright() as pw:
            br=pw.chromium.launch(executable_path=str(chrome),args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            ctx=br.new_context()
            def route(q):
                u=q.request.url
                if u.startswith(org+'/'):return q.continue_()
                if u not in urls:unexpected.append(urlsplit(u).netloc);return q.abort()
                kind,physical=urls[u];payload=(s/physical).read_bytes() if kind=='embedded-step' else subprocess.check_output(['git','-C',str(repo),'show',revision+':'+physical])
                requests.append(u);return q.fulfill(status=200,body=payload,headers={'Access-Control-Allow-Origin':org,'Content-Type':'application/octet-stream'})
            ctx.route('**/*',route);p=ctx.new_page();p.on('pageerror',lambda e:js.append(str(e)))
            for kind,ds in kinds.items():
                eid,u,size=sorted(ds.values(),key=lambda z:z[2])[len(ds)//2];n=len(requests)
                p.goto(org+'/ESKD-altium-libraries/#/component/'+eid+'?tab=3d');cta=p.get_by_role('button',name='Открыть 3D',exact=True);cta.wait_for()
                assert len(requests)==n,'source model was fetched before opening 3D'
                cta.click();p.locator('.step-viewer[data-state=ready] canvas').wait_for(timeout=90000);assert requests[n:]==[u],requests[n:]
                link=p.locator('.model-pane a.file-download').get_attribute('href');assert link==u,(link,u)
                examples[kind]={'id':eid,'exactOriginalBytes':size,'lazyFetches':1}
            assert not unexpected and not js,(unexpected,js);ctx.close();br.close()
    finally:serv.shutdown();serv.server_close();t.join()
    return {'verification':'all production model addresses and source hashes; 2 actual Chromium STEP loads using isolated replay of immutable cross-origin responses','noPublishedStepFiles':True,'uniquePayloads':{k:len(v) for k,v in kinds.items()},'testedLiveUI':examples,'externalInternetRequests':0,'limits':'Raw CORS endpoint itself was privately sampled separately. No production host, GitHub Pages deploy or CDN availability is claimed.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--staged',type=Path,required=True);p.add_argument('--chromium',type=Path,required=True);a=p.parse_args();print(json.dumps(test(a.repo.resolve(),a.staged.resolve(),a.chromium),indent=2))
