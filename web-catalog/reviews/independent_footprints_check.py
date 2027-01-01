#!/usr/bin/env python3
"""Compare exported drawings and physical labels to KiCad read of Altium.
Native non-electrical drawing records must not count as extra physical contacts."""
import argparse,json,math,sys
from collections import Counter,defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
def compare(site,truth):
 src=json.loads(truth.read_text()); gfx=json.loads((site/'data/graphics.json').read_text());stat=Counter();bad=[]
 for fid,s in src['footprints'].items():
    fp=gfx['footprints'][fid]; pads=s['pads']; er=lambda message:bad.append([s['ref'],message])
    attrs={'padCount':len(pads),'holeCount':sum(max(x['drill'])>0 for x in pads),'npthCount':sum(x['npth'] for x in pads),'slotCount':sum(x['drill'][0]!=x['drill'][1] for x in pads),'conductivePadCount':sum(not x['npth'] for x in pads)}
    for k,v in attrs.items():
        stat[k]+=v
        if fp.get(k)!=v:er(f'{k}: generated {fp.get(k)}, independent {v}')
    labels=defaultdict(list);actual=defaultdict(list)
    tree=ET.parse(site/fp['svg'])
    for n in tree.findall('.//*[@data-layer="pad-labels"]/*'):
        labels[n.text].append((float(n.get('x')),float(n.get('y'))))
    for pad in pads:
        if pad['number'] and not pad['npth']:actual[pad['number']].append(tuple(pad['xy']))
    for number in set(actual)|set(labels):
        a,b=list(labels[number]),list(actual[number])
        for xy in a:
            if not b:er(f'extra electrical label {number}');continue
            i=min(range(len(b)),key=lambda i:math.dist(xy,b[i]))
            if math.dist(xy,b[i])>=.010:er(f'electrical label {number} deviates >=10 um')
            b.pop(i);stat['comparedLabelCoordinates']+=1
        if b:er(f'missing electrical label {number}')
    stat['footprints']+=1
 return {'verification':'KiCad 10 Altium reader vs source-rendered SVG and native footprint metadata','revision':src['commit'],'counts':dict(stat),'centerCoordinateToleranceMm':.010,'failures':bad}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path);p.add_argument('--truth',required=True,type=Path);a=p.parse_args();res=compare(a.out,a.truth);print(json.dumps(res,ensure_ascii=False,indent=2));sys.exit(bool(res['failures']))
