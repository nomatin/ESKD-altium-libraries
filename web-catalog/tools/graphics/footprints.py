"""Compose AltiumMonkey's native fab films, preserving a common mm coordinate system.
These are inspection illustrations (apertures shown positive), not Gerbers."""
from __future__ import annotations
from copy import deepcopy
from math import isfinite
from .thumbnails import make_thumb
import re
import xml.etree.ElementTree as ET

SVG='{http://www.w3.org/2000/svg}'
ET.register_namespace('',SVG[1:-1])
# A print-friendly palette: each legend swatch is exactly the ink used in its film.
COLORS={'TOP':'#bb742e','BOTTOM':'#426493','TOPOVERLAY':'#233e53','BOTTOMOVERLAY':'#697498',
        'TOPPASTE':'#b94979','BOTTOMPASTE':'#954790','TOPSOLDER':'#148461','BOTTOMSOLDER':'#299683',
        'MECHANICAL13':'#16807b','MECHANICAL15':'#9458a1','DRILLS':'#526e7b','PAD-LABELS':'#273445'}
ROLE_COLOR={'conductor':'#a66e25','solder_mask':'#168862','paste':'#a75689','silkscreen':'#244657',
            'mechanical':'#397c91','keepout':'#c44151','holes':'#fafcfc'}
LABELS={'TOP':'Медь · верх','BOTTOM':'Медь · низ','TOPOVERLAY':'Шелкография · верх','BOTTOMOVERLAY':'Шелкография · низ',
        'TOPPASTE':'Паста · верх','BOTTOMPASTE':'Паста · низ','TOPSOLDER':'Маска · верх','BOTTOMSOLDER':'Маска · низ',
        'DRILLS':'Отверстия','PAD-LABELS':'Номера площадок','KEEPOUT':'Запрет трассировки'}
# Generated derivative files from the fab writer, not additional physical
# layers present in this footprint. Neither duplicate pad masters nor
# mask covers without a board profile should be shown as another CAD layer.
SYNTHETIC={'mask_cover','pad_master','drill_drawing','drill_guide','profile'}
def _paint_rank(key,role):
    if role=='mechanical':return 30
    if key=='BOTTOM':return 10
    if key=='TOP':return 20
    if role=='silkscreen':return 80
    if role in {'solder_mask','paste'}:return 50 if role=='solder_mask' else 60
    if role=='holes':return 90
    return 40

def _fmt(v):return format(float(v),'.7g')

def _aperture_ink(root,colour):
    # The writer emits each selected positive film in black including its
    # shape boundary, with no synthetic board background. Recolour ink only.
    for e in root.iter():
        for key in ('fill','stroke'):
            if e.get(key,'').lower() in {'#000000','#000','black'}:
                e.set(key,colour)

def _local(tag):return tag.rsplit('}',1)[-1]

def render_footprint(lib,ref,dest,relbase,fid):
    fp=lib.find_footprint(ref)
    if fp is None:raise ValueError('Native footprint reference not found')
    raw=fp.to_layer_svgs(clip_holes=False,metadata=True)
    problems=[d for d in raw.diagnostics if d.severity=='error']
    if problems:raise ValueError('; '.join(f'{d.code}: {d.message}' for d in problems))
    layers=[];groups={};frame=None;origin=None
    for name,file in raw.items():
        key=file.key or name.removesuffix('.svg')
        if not file.count or file.role in SYNTHETIC:continue
        if file.status!='written':raise ValueError(f'{key}: {file.status}')
        tree=ET.fromstring(file.data)
        if tree.get('data-unit-nm')!='1000000':raise ValueError('Unexpected SVG coordinate scale')
        if tree.get('data-polarity','positive')!='positive':raise ValueError('Unexpected native film polarity')
        v=tuple(map(float,tree.get('viewBox').split()));org=tree.get('data-origin-nm')
        if frame is not None and (frame!=v or origin!=org):raise ValueError('Native layer registration mismatch')
        frame=v;origin=org
        if not re.fullmatch(r'[A-Z0-9_-]+',key): raise ValueError(f'Unsupported layer key: {key}')
        lid=key.lower();role=file.role
        if lid in groups:raise ValueError('Duplicate layer ID')
        color=COLORS.get(key,ROLE_COLOR.get(role,'#6a7180'));display=key in ('TOP','TOPOVERLAY','DRILLS')
        source_name=tree.get('data-layer',key)
        label=LABELS.get(key)
        if label is None and key.startswith('MECHANICAL'): label=f'Механика {key.removeprefix("MECHANICAL")}'
        if label is None:label=source_name
        group=ET.Element(SVG+'g',{'data-layer':lid,'data-role':role,'display':'inline' if display else 'none'})
        # Mask/paste overlays must not completely obscure copper when toggled.
        if role in {'solder_mask','paste'}:group.set('opacity','0.59')
        for child in list(tree):
            _aperture_ink(child,color)
            # Fab source IDs are record indices, not user-facing pad numbers.
            # Supply a native tooltip from the source record when hovering an
            # actual copper flash. Technical NPTH tags are not electrical pins.
            idx=re.fullmatch(r'pad\.(\d+)',child.get('data-id',''))
            if role=='conductor' and child.get('data-kind')=='pad_land' and idx:
                pad=fp.pads[int(idx.group(1))]
                px,py=pad.pad_center_mils()
                caption=(f'Площадка {pad.designator}' if pad.designator else 'Безымянная площадка')
                if pad.hole_size and not pad.is_plated:caption='Неметаллизированное отверстие'
                ET.SubElement(child,SVG+'title').text=f'{caption} · X {px*.0254:.3f} мм · Y {py*.0254:.3f} мм'
            for e in child.iter():
                e.attrib.pop('data-kind',None); e.attrib.pop('data-id',None)
            group.append(child)
        layers.append({'id':lid,'label':label,'nativeName':source_name,'color':color,'role':role,
                       'side':tree.get('data-side','none'),'defaultVisible':display,'items':file.count})
        groups[lid]=group
    if not frame or not layers: raise ValueError('Empty native footprint')
    if not any(x['defaultVisible'] for x in layers):
        layers[0]['defaultVisible']=True;groups[layers[0]['id']].set('display','inline')
    x,y,w,h=frame
    if not all(map(isfinite,frame)) or min(w,h)<=0:raise ValueError('Invalid native drawing dimensions')
    minpad=max(.05,min(w,h)*.07)
    g=ET.Element(SVG+'svg',{'viewBox':' '.join(map(_fmt,(x-minpad,y-minpad,w+2*minpad,h+2*minpad))),
        'width':_fmt(w+2*minpad)+'mm','height':_fmt(h+2*minpad)+'mm','data-unit-nm':'1000000',
        'data-origin-nm':origin,'role':'img','aria-label':ref})
    ET.SubElement(g,SVG+'title').text=ref
    if 'drills' in groups:
        # Keep a bright opening against copper, but don't lose a hole when all
        # other layers are hidden on a white field. Clip its thin dark rim to
        # the union of EXACT drilled outlines; no apparent diameter growth.
        drill=groups['drills']; clip_id='drill-apertures-'+fid
        defs=ET.SubElement(g,SVG+'defs')
        cp=ET.SubElement(defs,SVG+'clipPath',{'id':clip_id,'clipPathUnits':'userSpaceOnUse'})
        for e in list(drill):
            if _local(e.tag) not in {'circle','path','rect','ellipse','polygon'} or e.get('fill','none')=='none':
                raise ValueError('Unrecognized filled drill outline')
            mask=deepcopy(e);mask.set('fill','#000');mask.set('stroke','none'); cp.append(mask)
            e.set('fill','#f5f8f9');e.set('stroke',COLORS['DRILLS']);e.set('stroke-width','1.6px')
            e.set('vector-effect','non-scaling-stroke')
            e.set('stroke-linejoin','round')
        drill.set('clip-path',f'url(#{clip_id})')
    for layer in sorted(layers,key=lambda e:(_paint_rank(e['id'].upper(),e['role']),e['id'])):
        g.append(groups[layer['id']])
    # Explicit optional *annotation* layer: preserve native pad numbers and centres.
    # Do not place labels for unnamed physical mounting holes.
    own=ET.Element(SVG+'g',{'data-layer':'pad-labels','data-role':'annotation','display':'none',
        'fill':COLORS['PAD-LABELS'],'font-family':'sans-serif','font-weight':'600','text-anchor':'middle',
        'dominant-baseline':'central','pointer-events':'none'})
    physical=[p for p in fp.pads if p.hole_size>0 or p.layer_ref().family.value=='signal' or p.layer_ref().token=='MULTILAYER']
    conductive=[p for p in physical if not (p.hole_size>0 and not p.is_plated)]
    for p in conductive:
        d=str(p.designator or '')
        if not d:continue
        px,py=p.pad_center_mils()
        a,b=abs(p.top_width)*0.00000254,abs(p.top_height)*0.00000254
        if min(a,b)<=0:continue
        size=min(1.,.75*min(a,b),.72*max(a,b)/len(d))
        el=ET.SubElement(own,SVG+'text',{'x':_fmt(px*.0254),'y':_fmt(-py*.0254),'font-size':_fmt(size)})
        el.text=d
    if len(own):
        g.append(own)
        layers.append({'id':'pad-labels','label':LABELS['PAD-LABELS'],'nativeName':'Pad designator annotations',
                       'color':COLORS['PAD-LABELS'],'role':'annotation','side':'none','defaultVisible':False,'items':len(own)})
    # Compact thumbnail: same real shapes, never package icons. Hidden layers including
    # courtyard and solder paste do not need to be transferred on catalog list pages.
    preview=deepcopy(g)
    for child in list(preview):
        if child.get('display')=='none':preview.remove(child)
    # CairoSVG has no SVG2 non-scaling-stroke support. Raster previews are
    # final-resolution images: express their rim in native mm for a 320px
    # fit, keeping it clipped by the identical, untouched source aperture.
    for e in preview.iter():
        if e.get('vector-effect')=='non-scaling-stroke':
            e.attrib.pop('vector-effect',None); e.set('stroke-width',_fmt(max(w,h)*1.6/320))
    seen=set()
    for part in g.iter():
        if _local(part.tag) in {'script','foreignObject','image','use','a'}:raise ValueError('Non-standalone SVG content')
        ident=part.get('id')
        if ident:
            if ident in seen:raise ValueError('Duplicate native SVG IDs')
            seen.add(ident)
    (dest/f'{fid}.svg').write_bytes(ET.tostring(g,encoding='utf-8'))
    make_thumb(ET.tostring(preview,encoding='utf-8'),dest/f'{fid}-preview.webp')
    # Stored dimensions describe the complete drawable library extents, not a component's case.
    holes=sum(1 for p in fp.pads if p.hole_size>0)+sum(1 for v in fp.vias if v.hole_size>0)
    actual_holes=next((x['items'] for x in layers if x['id']=='drills'),0)
    if holes!=actual_holes:raise ValueError(f'Native hole coverage {actual_holes}/{holes}')
    return {'status':'ready','svg':f'{relbase}/{fid}.svg','preview':f'{relbase}/{fid}-preview.webp','layers':layers,
            'widthMm':round(w,6),'heightMm':round(h,6),'boundsMm':[round(n,6) for n in (x,-(y+h),x+w,-y)],
            'padCount':len(physical),'nativePadRecords':len(fp.pads),'conductivePadCount':len(conductive),'holeCount':actual_holes,'slotCount':sum(p.hole_size>0 and p.hole_shape==2 for p in fp.pads),
            'npthCount':sum(p.hole_size>0 and not p.is_plated for p in fp.pads)}
