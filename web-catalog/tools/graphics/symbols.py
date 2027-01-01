"""Generate a fresh Altium-native drawing; no PDF screenshots or stored IDs."""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
import math
import re
import xml.etree.ElementTree as ET

import fitz
from altium_monkey import SchPaintSvgOptions
from altium_monkey.sch_paint_ir import _producer_schlib
from altium_monkey.altium_font_resolver import (
    build_default_font_resolver_config, set_default_font_resolver_config, resolve_font_with_style,
)
from .thumbnails import make_thumb
from .fields import fix_fields, fix_known_literal, KINDS

SVG = '{http://www.w3.org/2000/svg}'
ET.register_namespace('', SVG[1:-1])

def configure_fonts():
    # Keep explicit SchLib pin annotations; remove only *inferred* library-editor
    # direction arrows. The exact AltiumMonkey producer API is dependency-pinned.
    if not getattr(_producer_schlib._symbol_context, '_catalog', False):
        original = _producer_schlib._symbol_context
        def catalog_context(*args, **kwargs):
            result = original(*args, **kwargs)
            result.show_pin_direction = False
            return result
        catalog_context._catalog = True
        _producer_schlib._symbol_context = catalog_context
    c = build_default_font_resolver_config()
    set_default_font_resolver_config(replace(c, substitutions={
        **c.substitutions, 'Altium GOST Type A': ('osifont',)}))
    actual = []
    for family, italic in (('Altium GOST Type A', True), ('Arial', True), ('Times New Roman', False)):
        resolved = resolve_font_with_style(family, bold=False, italic=italic).to_dict()
        actual.append({k: resolved[k] for k in ('requested_family','requested_italic','resolved_name','status')})
    return actual

def repair_hook_caps(svg, lib, ref):
    """Use a butt end exactly when two native round ends presently erase an
    intended, nonzero 10mil gap. Never touch the redesigned source junctions.
    Inputs matched by geometry *as well as* symbol/ref and source record ID.
    No positions, stroke widths, pin tip or layer are changed."""
    if lib.filepath.name != 'MY_LIB_Semiconductors_IEC.SchLib' or ref not in {
        'Schottky_AK','Schottky_1A3C','Schottky_Series_132'
    }:
        return svg, []
    symbol = lib.get_symbol(ref)
    root = ET.fromstring(svg)
    gids = {g.get('id'):g for g in root.iter() if g.get('id')}
    fixes = []
    for obj in symbol.objects:
        vertices = getattr(obj,'vertices',()) or ()
        if len(vertices)!=8 or type(obj).__name__!='AltiumSchPolyline':
            continue
        uid=obj.unique_id
        g=gids.get(uid)
        if g is None: continue # record belongs to a different display mode
        lines=list(g)
        if len(lines)!=7 or any(e.tag!=SVG+'line' for e in lines):continue
        points=[(float(lines[0].get('x1')),float(lines[0].get('y1')))]
        for line in lines:
            if points[-1]!=(float(line.get('x1')),float(line.get('y1'))):break
            points.append((float(line.get('x2')),float(line.get('y2'))))
        if len(points)!=8 or any(abs(v.x_frac)+abs(v.y_frac)>0 for v in vertices): continue
        if any(math.dist(a,(10*v.x,10*v.y))>.001 for a,v in zip(points,vertices)):continue
        x,y=points[3]; ex,ey=points[4]
        if x!=ex or max(abs(points[i][0]-x)-10 for i in [0,-1])>1e-4:continue
        if not all(abs(abs(points[i][0]-x)-10)<.001 and min(y,ey)<=points[i][1]<=max(y,ey) for i in [0,-1]):continue
        attrs={k:v for k,v in lines[0].attrib.items() if k not in ('x1','y1','x2','y2')}
        w=float(attrs['stroke-width'])
        if not 10<=w<20:continue # no optical closure or vertically touching geometry
        if any({k:v for k,v in l.attrib.items() if k not in ('x1','y1','x2','y2')}!=attrs for l in lines):continue
        for line in lines:g.remove(line)
        ET.SubElement(g,SVG+'polyline',{**attrs,'points':' '.join(f'{a:.7g},{b:.7g}' for a,b in points),
            'stroke-linecap':'butt','stroke-linejoin':'round','fill':'none'})
        fixes.append({'kind':'catalog-only-hook-cap','uid':uid,'gapMil':round(10-w/2,4)})
    return (ET.tostring(root, encoding='unicode') if fixes else svg), fixes

def render_symbol(lib, ref, dest, relbase, sid):
    s=lib.get_symbol(ref)
    if s is None:raise ValueError('Native symbol reference not found')
    lib.show_comments_designators=True
    entries=[]; notes=[]
    parts=max(1,s.part_count); modes=max(1,s.display_mode_count)
    for m in range(modes):
        for p in range(1,parts+1):
            svg=lib.symbol_to_svg(ref,part_id=p,display_mode=m,options=
                SchPaintSvgOptions(text_mode='paths',padding_mil=300,background=None))
            if 'data-render-incomplete' in svg: raise ValueError(f'Native SVG incomplete at part {p}, mode {m+1}')
            svg,a=fix_fields(svg,lib,ref,p,m);svg,b=fix_known_literal(svg,lib,ref,p,m);svg,c=repair_hook_caps(svg,lib,ref)
            if a or b or c:notes.extend({'part':p,'mode':m+1,**n} for n in [*a,*b,*c])
            vb=list(map(float,re.search(r'viewBox="([^"]+)"',svg).group(1).split()))
            # Glyph paths sometimes extend beyond native primitive bounds. Size
            # from actual drawn ink at 25mil fixed margin, no drawing scaling.
            with fitz.open(stream=svg.encode(),filetype='svg') as svg_doc:
                raw_pdf=svg_doc.convert_to_pdf()
            with fitz.open('pdf',raw_pdf) as pdf:
                page=pdf[0];page_w,page_h=page.rect.width,page.rect.height
                boxes=[fitz.Rect(v) for kind,v in page.get_bboxlog() if kind in KINDS]
                boxes=[r for r in boxes if not all(abs(v-w)<.1 for v,w in zip(r,page.rect))]
                if not boxes:raise ValueError(f'No drawn graphics at part {p}, mode {m+1}')
                extent=fitz.Rect(boxes[0])
                for box in boxes[1:]:extent|=box
            sx=vb[2]/page_w;sy=vb[3]/page_h
            x,y=vb[0]+extent.x0*sx-25,vb[1]+extent.y0*sy-25
            w,h=extent.width*sx+50,extent.height*sy+50
            svg=re.sub(r'(<svg\b[^>]*?\b)width="[^"]+"',lambda z:z[1]+f'width="{w*.096:.6f}"',svg,count=1)
            svg=re.sub(r'(<svg\b[^>]*?\b)height="[^"]+"',lambda z:z[1]+f'height="{h*.096:.6f}"',svg,count=1)
            svg=re.sub(r'viewBox="[^"]+"',f'viewBox="{x:.6f} {y:.6f} {w:.6f} {h:.6f}"',svg,count=1)
            filename=f'{sid}-p{p}-m{m+1}.svg';(dest/filename).write_text(svg,encoding='utf-8')
            if p==1 and m==0:make_thumb(svg,dest/f'{sid}-preview.webp')
            entries.append({'part':p,'mode':m+1,'svg':f'{relbase}/{filename}'})
    return {'status':'ready','views':entries,'preview':f'{relbase}/{sid}-preview.webp','partCount':parts,
            'modeCount':modes,**({'presentationNotes':notes} if notes else {})}
