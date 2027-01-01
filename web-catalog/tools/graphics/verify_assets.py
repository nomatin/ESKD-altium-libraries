"""Verify actual SVG ink bounds, manifest/view links, image bytes, and registered layer geometry."""
from __future__ import annotations
import argparse,collections,io,json,xml.etree.ElementTree as ET
from pathlib import Path
import fitz
from PIL import Image

def check(manifest):
    root=manifest.parent.parent.resolve();gf=json.loads(manifest.read_text())
    out={'sourceCommit':gf['sourceCommit'],'verified':{},'errors':[]};counts=collections.Counter()
    def resolve(asset):
        p=(root/asset).resolve()
        if not p.is_relative_to(root):raise ValueError('Asset path escaped root')
        return p
    def read_svg(uri):
        path=resolve(uri);svg=path.read_bytes();x=ET.fromstring(svg)
        if not x.tag.endswith('}svg'):raise ValueError('Bad SVG root')
        for q in x.iter():
            if q.tag.rsplit('}',1)[-1] in {'script','foreignObject','image','iframe'}:raise ValueError('Non-standalone node')
            if any(k.lower().startswith('on') or (k.rsplit('}',1)[-1] in {'href','src'} and not s.startswith('#')) for k,s in q.attrib.items()):
                raise ValueError('External/active reference')
        return svg,x
    for kind in ('symbols','footprints'):
        for ident,asset in gf[kind].items():
            try:
                status=asset['status']
                if status!='ready':raise ValueError(f'not ready: {status}')
                preview=resolve(asset['preview'])
                with Image.open(preview) as img:
                    if img.format!='WEBP' or min(img.size)<=0 or not img.convert('RGBA').getchannel('A').getbbox():raise ValueError('Invalid thumbnail')
                counts['previews']+=1
                if kind=='symbols':
                    keys={(v['part'],v['mode']) for v in asset['views']}
                    target={(p,m) for p in range(1,asset['partCount']+1) for m in range(1,asset['modeCount']+1)}
                    if keys!=target or len(keys)!=len(asset['views']):raise ValueError('Missing/duplicate native view')
                    for v in asset['views']:
                        svg,x=read_svg(v['svg'])
                        if x.find('.//{*}text') is not None:raise ValueError('Non-outlined symbol text')
                        with fitz.open(stream=svg,filetype='svg') as d:
                            pdf=d.convert_to_pdf()
                        with fitz.open('pdf',pdf) as d:
                            page=d[0];boxes=[fitz.Rect(b) for k,b in page.get_bboxlog() if k in ('fill-path','stroke-path','fill-text','stroke-text','fill-image')]
                            if not boxes:raise ValueError('Blank symbol')
                            for b in boxes:
                                if min(b.x0,b.y0)<-.12 or max(b.x1-page.rect.width,b.y1-page.rect.height)>.12:
                                    raise ValueError(f'Clipped geometry in {v["svg"]}')
                        counts['symbolViews']+=1
                    counts[kind]+=1
                else:
                    _,x=read_svg(asset['svg']);ids=[q.get('data-layer') for q in x if q.get('data-layer')]
                    layers={l['id']:l for l in asset['layers']}
                    if sorted(ids)!=sorted(layers):raise ValueError('Layer group mismatch')
                    for group in x:
                        if not (lid:=group.get('data-layer')):continue
                        if not list(group.iter())[1:] or (group.get('display')!='none')!=layers[lid]['defaultVisible']:
                            raise ValueError(f'Empty group or wrong visibility: {lid}')
                    counts['nonEmptyLayerGroups']+=len(ids); counts[kind]+=1
            except Exception as e:out['errors'].append([ident,asset['ref'],str(e)])
    out['verified']=dict(counts);return out
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--manifest',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    opt=a.parse_args();d=check(opt.manifest);opt.out.write_text(json.dumps(d,ensure_ascii=False,indent=2));print(d['verified'],f"errors {len(d['errors'])}")
    if d['errors']:raise SystemExit(2)
