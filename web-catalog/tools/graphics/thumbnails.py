"""Small, genuine list previews from generated SVG. Full vector stays lazy."""
from __future__ import annotations
from io import BytesIO
import math
import xml.etree.ElementTree as ET
import cairosvg
from PIL import Image,ImageChops

def _carry_linecaps(root):
    # CairoSVG 2.9.1 doesn't override an inherited round cap with explicit butt.
    # Avoid that code path: expand inheritance within this thumbnail ONLY. The
    # stored vector is unchanged, so compliant browsers render native SVG.
    def walk(e,parent):
        cap=e.attrib.pop('stroke-linecap',parent)
        if len(e)==0 and cap:e.set('stroke-linecap',cap)
        for child in e:walk(child,cap)
    walk(root,None)

def make_thumb(svg,path,size=320):
    tree=ET.fromstring(svg)
    w,h=map(float,tree.get('viewBox').split()[-2:])
    if min(w,h)<=0:raise ValueError('Empty thumbnail viewBox')
    # 2x raster first for small analog lines and tiny pads. Downsample once.
    scale=2*size/max(w,h)
    _carry_linecaps(tree)
    png=cairosvg.svg2png(bytestring=ET.tostring(tree,encoding='utf-8'),output_width=max(1,round(w*scale)),
                        output_height=max(1,round(h*scale)))
    img=Image.open(BytesIO(png)).convert('RGBA')
    if not img.getchannel('A').getbbox():raise ValueError('Empty native thumbnail')
    # A manufacturer's mechanical reference text can sit far from the active
    # copper. Fit the actual *visible* layer set for thumbnails only. Don't
    # alter shared full SVG geometry, coordinate frame or dimension labels.
    rgb=Image.new('RGB',img.size,'white')
    rgb.paste(img,mask=img.getchannel('A'))
    box=ImageChops.difference(rgb,Image.new('RGB',img.size,'white')).getbbox()
    if not box: raise ValueError('No contrast in rendered CAD thumbnail')
    img=img.crop(box)
    scale=min(size/img.width,size/img.height)
    target=tuple(max(1,round(z*scale)) for z in img.size)
    img=img.resize(target,Image.Resampling.LANCZOS)
    # Lossless preserves all original edge/tint pixels; no JPEG halos.
    img.save(path,format='WEBP',lossless=True,method=4)
