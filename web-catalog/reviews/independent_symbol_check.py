#!/usr/bin/env python3
"""Read SchLib compact pins with the library's non-renderer CFB reader and
check actual SVG wiring segments. No imports from website or 2D renderer."""
import argparse, csv, hashlib, json, math, sys
from pathlib import Path
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET

def verify(repo, dist):
    sys.path.insert(0,str(repo.resolve()/'utils'))
    from validate_pin_geometry import load_lib
    manifest=json.loads((dist/'data/graphics.json').read_text())
    libs={p:load_lib(repo/p) for p in {v['library'] for v in manifest['symbols'].values()}}
    count=Counter();errors=[]
    for sid,s in manifest['symbols'].items():
        head,pins=libs[s['library']][s['ref']]
        expected={(p,m) for p in range(1,max(1,int(head.get('PartCount',1))-1)+1) for m in range(1,max(1,int(head.get('DisplayModeCount',1)))+1)}
        views={(v['part'],v['mode']) for v in s['views']}
        if views!=expected or len(views)!=len(s['views']):errors.append([s['ref'],'part/mode mismatch'])
        for v in s['views']:
            count['svg_views']+=1
            r=ET.parse(dist/v['svg'])
            seen=defaultdict(list)
            for el in r.iter():
                if el.tag.rsplit('}',1)[-1]!='line':continue
                t=tuple(float(el.get(k)) for k in ('x1','y1','x2','y2'))
                for tt in (t,t[2:]+t[:2]):seen[tuple(round(x) for x in tt)].append(tt)
            for pin in pins:
                if pin['mode']!=v['mode']-1 or pin['part'] not in (0,-1,v['part']):continue
                if pin.get('pin_frac_payload'):errors.append([s['ref'],pin['number'],'fractional pin position unsupported']);continue
                if not pin['length']:count['intentionally_zero_length']+=1;continue
                if pin['flags']&4:count['source_hidden']+=1;continue
                coords=tuple(x*10 for x in pin['body']+pin['hot'])
                if not any(max(abs(i-j) for i,j in zip(coords,t))<.004 for t in seen[coords]):
                    errors.append([s['library'],s['ref'],v['part'],v['mode'],pin['number'],'source segment missing'])
                else:count['matching_visible_leads']+=1
            if len(seen)==0:count['views_without_line_primitives']+=1
    return {'verification':'compact native pin body and tip coordinates vs SVG line geometry in native drawing space','source':manifest['sourceCommit'],'counts':dict(count),'maxVertexDeviationMil':.004,'failures':errors,'limits':'Checks actual lead coordinates and per-standard source views, not typography, ink overlap, model fit or physical manufactured geometry.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    res=verify(a.repo,a.out);print(json.dumps(res,ensure_ascii=False,indent=2));sys.exit(bool(res['failures']))
