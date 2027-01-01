#!/usr/bin/env python3
"""Cross-check STEP association, exact bytes and placement of every active instance.
Source truth must come from independent_geometry_truth.py (KiCad plus compound
stream extraction). No remote requests; immutable raw URLs are checked against Git."""
from argparse import ArgumentParser
from collections import Counter
import gzip,hashlib,json,math,sys,subprocess
from pathlib import Path
from urllib.parse import unquote,urlsplit

def verify(repo,site,truth):
    inp=json.loads(truth.read_text())
    out=json.loads((site/'data/models.json').read_text())
    src=inp['footprints']; dst=out['footprints'];counts=Counter()
    bad=[];cache={};remotechecked=set()
    def check(v,note):
        if not v:bad.append(note)
    same=lambda x,y:len(x)==len(y) and all(math.isclose(a,b,abs_tol=1e-5) for a,b in zip(x,y))
    check(set(src)==set(dst),'active footprint set mismatch')
    check(inp['commit']==out['build']['commit'],'model manifest/source revision mismatch')
    for fid,s in src.items():
        d=dst[fid]; compared=set();allsha={h for m in s['models'] for h in m['sha256']}
        check(len(d['models'])==len(s['models']),f'{s["ref"]}: different number of STEP instances')
        for component in d['models']:
            counts['stepInstances']+=1
            digest=component['sha256']; srcFile=component['source']['filename']; placements=s['models']
            sourced=[a for a in placements if digest in a['sha256'] and a['name'].lower()==srcFile.lower()]
            check(len(sourced)==1,f'{s["ref"]}: hash not assigned uniquely to this embedded model name')
            if not sourced:continue
            expected=sourced[0]
            key=component['localUrl']
            if digest not in cache:
                raw=gzip.decompress((site/key).read_bytes())
                computed=hashlib.sha256(raw).hexdigest()
                valid=(raw.lstrip().startswith(b'ISO-10303-21;') and len(raw)==component['byteLength'] and computed==digest)
                cache[digest]=(key,valid)
            check(cache[digest]==(key,True),f'{s["ref"]}: local byte/hash mismatch')
            u=component.get('url')
            if u and digest not in remotechecked:
                actual=urlsplit(u);prefix='/'+out['build']['repository']+'/'+inp['commit']+'/'
                path=unquote(actual.path)
                check(actual.scheme=='https' and actual.netloc=='raw.githubusercontent.com' and path.startswith(prefix) and not actual.query,f'{s["ref"]}: URL is not immutable raw repository')
                blobpath=path[len(prefix):]
                raw=subprocess.check_output(['git','-C',str(repo),'show',inp['commit']+':'+blobpath])
                check(hashlib.sha256(raw).hexdigest()==digest,f'{s["ref"]}: Git blob did not match assigned model')
                remotechecked.add(digest)
            t=component['transform'];check(same(t['offsetMm'],expected['offsetMm']) and same(t['scale'],expected['scale']) and same(t['rotationDeg'],[-a for a in expected['rotationDeg']]),f'{s["ref"]}: rotation/placement diverges from independent reader')
            if component.get('nominalProxy'):counts['nominalInstances']+=1
        check(d['board']['kind']=='illustrative-coupon',f'{s["ref"]}: coupon must not be a fabricated source board')
        bf=site/d['board']['url']; raw=bf.read_bytes()
        if bf.suffix=='.gz':raw=gzip.decompress(raw)
        b=json.loads(raw);check(b['units']=='mm' and b['type']=='illustrative-coupon',f'{s["ref"]}: bad units or board claim')
        check(len(b['holes'])==sum(max(p['drill'])>0 for p in s['pads']),f'{s["ref"]}: incorrect drill contours on 3D board')
        # Geometry check orthogonal to reader-to-reader coordinate comparison:
        # each drill contour's bounding box centre must cover the source pad's drill centre.
        bboxes=[]
        for v in b['holes']:
            xx, yy=zip(*v['outline']); bboxes.append((min(xx),min(yy),max(xx),max(yy)))
        for p in s['pads']:
            if max(p['drill'])<=0:continue
            x,y=p['xy'];y=-y
            check(any(x0-.001<=x<=x1+.001 and y0-.001<=y<=y1+.001 for x0,y0,x1,y1 in bboxes),f'{s["ref"]}: drill matched to wrong native pad')
            counts['checked3dDrills']+=1
        counts[d['representation']]+=1
    counts['uniqueStepPayloads']=len(cache);counts['matchedPinnedGitFiles']=len(remotechecked)
    return {'verification':'independent source/bytes/transforms/board','counts':dict(counts),'failures':bad,'limits':'Numeric transform convention and source byte identity tested, not dimensional manufacturer fit; manual browser projection review and BRep checks are separate.'}
if __name__=='__main__':
    p=ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--truth',type=Path,required=True);a=p.parse_args()
    res=verify(a.repo,a.out,a.truth);print(json.dumps(res,ensure_ascii=False,indent=2));sys.exit(bool(res['failures']))
