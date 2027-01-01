#!/usr/bin/env python3
"""Exercise the actual Python preview launcher, including Windows MIME ambiguity.
Only local process MIME registration is simulated; source files & registry untouched."""
from argparse import ArgumentParser
import json,re,subprocess,sys
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from urllib.request import urlopen

def run(root,launcher):
    # Some Windows hosts register .js as text/plain. A strict module loader
    # requires JavaScript MIME even when the host registry defaults are wrong.
    shim="import mimetypes,runpy,sys;mimetypes.init();mimetypes.add_type('text/plain','.js');sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0],run_name='__main__')"
    proc=subprocess.Popen([sys.executable,'-u','-c',shim,str(launcher),'--root',str(root),'--no-open','--port','0'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        line=proc.stdout.readline().strip();u=re.search(r"http://127\.0\.0\.1:[0-9]+/[^ ]*",line)
        assert u and urlsplit(u[0]).hostname=='127.0.0.1',line
        target=u[0].split('#')[0];types={}
        for name,expected in [('',{'text/html'}),('app.js',{'text/javascript','application/javascript'}),('styles.css',{'text/css'}),('data/catalog.json',{'application/json'}),('mark.svg',{'image/svg+xml'})]:
            with urlopen(urljoin(target,name),timeout=10) as res:
                typ=res.headers.get_content_type();types[name or 'index.html']=typ;assert res.status==200 and typ in expected,(name,typ)
                assert res.headers.get('X-Content-Type-Options')=='nosniff'
        with urlopen(urljoin(target,'vendor/step3d/occt-import-js.wasm.gz'),timeout=10) as res:
            assert res.read(2)==b'\x1f\x8b' and not res.headers.get('Content-Encoding'),'module worker must receive compressed bytes once'
        return {'result':'pass','pythonLauncher':'simulated incorrect local MIME for .js in an isolated Python process','bind':'IPv4 loopback only','actualPath':urlsplit(target).path,'types':types,'wasmGzipNoDoubleDecode':True,'limits':'Actual Windows command-shell and registry not executed; no public network used.'}
    finally:
        proc.terminate();proc.communicate(timeout=10)
if __name__=='__main__':
    p=ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--launcher',type=Path,required=True);a=p.parse_args();print(json.dumps(run(a.root,a.launcher),indent=2))
