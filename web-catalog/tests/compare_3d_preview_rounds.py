#!/usr/bin/env python3
"""Compare two real WebGL builds after the colour-drawcall/centering revision.
Crops compare physical silhouettes, not their different placements on canvas."""
import argparse,json,statistics
from pathlib import Path
import numpy as np
from PIL import Image,ImageChops
def packed(path):
    im=Image.open(path).convert('RGBA')
    mask=im.getchannel('A');bb=mask.getbbox()
    if not bb:raise ValueError(f'No visible pixels: {path.name}')
    return im.crop(bb)
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('old',type=Path);a.add_argument('new',type=Path);a.add_argument('--report',type=Path);args=a.parse_args()
    old_foot=json.loads((args.old.parents[1]/'data/models.json').read_bytes())['footprints']
    new_foot=json.loads((args.new.parents[1]/'data/models.json').read_bytes())['footprints']
    if old_foot.keys()!=new_foot.keys():raise ValueError('Different source footprint sets')
    ps=sorted(args.old.glob('*.webp'));stats=[];missing=[];tri_total=0
    for p in ps:
        other=args.new/p.name
        a_info,b_info=old_foot[p.stem],new_foot[p.stem]
        if a_info['previewMeta']['triangles']!=b_info['previewMeta']['triangles'] or a_info['previewMeta']['stepCount']!=b_info['previewMeta']['stepCount']:
            raise ValueError(f'{p.stem} STEP triangle/model counts changed')
        tri_total+=b_info['previewMeta']['triangles']
        if not other.is_file():missing.append(p.name);continue
        one,two=packed(p),packed(other)
        if one.size!=two.size:raise ValueError(f'{p.name} silhouette dimensions changed: {one.size} -> {two.size}')
        aa,bb=np.asarray(one),np.asarray(two)
        f1,f2=aa[:,:,3]>63,bb[:,:,3]>63
        iou=np.sum(f1&f2)/max(1,np.sum(f1|f2));inside=f1&f2
        mae=np.mean(np.abs(aa[:,:,:3].astype(float)-bb[:,:,:3].astype(float))[inside]) if np.any(inside) else 0
        stats.append({'id':p.stem,'silhouetteIoU':round(float(iou),6),'rgbMAE':round(float(mae),3)})
    if not stats or missing:raise ValueError(f'Missing paired images: {len(missing)}; compared {len(stats)}')
    report={'compared':len(stats),'unchangedStepTriangleTotal':tri_total,'minimumSilhouetteIoU':min(v['silhouetteIoU'] for v in stats),
            'medianRGBMAE_0_255':round(statistics.median(v['rgbMAE'] for v in stats),3),
            'maximumRGBMAE_0_255':max(v['rgbMAE'] for v in stats),'worst':sorted(stats,key=lambda x:(x['silhouetteIoU'],-x['rgbMAE']))[:5]}
    if args.report:args.report.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2)); assert report['minimumSilhouetteIoU']>=.985, 'Unexpected regression in physical silhouette'
if __name__=='__main__':main()
