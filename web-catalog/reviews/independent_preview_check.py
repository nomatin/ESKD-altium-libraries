#!/usr/bin/env python3
"""Verify every final published 3D poster. No viewer code imported or network.
This verifies artifact/source correspondence and pixel sanity, not CAD dimensions."""
import argparse, collections, hashlib, io, json
from pathlib import Path
from PIL import Image

def audit(out):
    manifest=json.loads((out/'data/models.json').read_text())
    inputs={k:v for k,v in manifest['footprints'].items()}
    dims=tuple(manifest.get('build',{}).get('previewRenderer',{}).get('size',[0,0]))
    counts=collections.Counter();errors=[];pixel_groups=collections.defaultdict(list);minarea=1.
    for fid,mod in inputs.items():
        def fail(s): errors.append(f"{mod['ref']}: {s}")
        if mod.get('previewStatus')=='unsupported':
            counts['unsupported']+=1
            if 'preview' in mod or not mod.get('previewError') or not mod.get('models'):fail('silent/unjustified unsupported entry')
            continue
        try:
            path=(out/mod['preview']).resolve();assert path.is_relative_to(out.resolve())
            meta=mod['previewMeta'];raw=path.read_bytes()
            if mod.get('previewStatus')!='ready':fail('not marked ready')
            if meta['representation']!=mod['representation']:fail('representation mismatch')
            if meta['bytes']!=len(raw) or meta['sha256']!=hashlib.sha256(raw).hexdigest():fail('encoded digest or size mismatch')
            if meta['stepCount']!=len([v for v in mod.get('models',[]) if v.get('transform',{}).get('visible',True)]):fail('receipt contains incorrect number of visible STEP bodies')
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                if im.size!=dims or tuple(meta['dimensions'])!=dims or im.format!='WEBP':fail('wrong size or format')
                rgba=im.convert('RGBA');alpha=rgba.getchannel('A');bounds=alpha.getbbox()
                if not bounds or max(abs(a-b) for a,b in zip(bounds,meta['visiblePxBounds']))>1:fail('actual decoded silhouette differs from renderer receipt')
                if bounds:
                    if min(bounds[0],bounds[1],dims[0]-bounds[2],dims[1]-bounds[3])<=0:fail('object touches edge; potential clipping')
                    cover=sum(alpha.histogram()[1:])/(dims[0]*dims[1]);minarea=min(minarea,cover)
                    if cover<.008:fail('not enough visible pixels')
                pixel_groups[hashlib.sha256(rgba.tobytes()).hexdigest()].append(fid)
            counts[mod['representation']]+=1;counts['webpChecked']+=1
        except (KeyError,ValueError,OSError,AssertionError) as e:fail(f'cannot verify: {e!r}')
    return {'verification':'all final STEP/native/bare posters decoded, receipt SHA/byte size, dimensions, actual alpha silhouette and source-type verified','counts':dict(counts),'distinctDecodedImages':len(pixel_groups),'smallestNonTransparentAreaPct':round(minarea*100,3),'dimensions':dims,'failures':errors,'limits':'A genuine but visually plausible CAD error still needs model/source and mechanical review; duplicate-looking parts may be legitimate.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();d=audit(a.out);print(json.dumps(d,ensure_ascii=False,indent=2));raise SystemExit(bool(d['failures']))
