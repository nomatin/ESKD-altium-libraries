#!/usr/bin/env python3
"""Read linked footprints using KiCad's independent Altium importer (pcbnew 10).
Writes 3D coupon meshes' 2D contours in native +Y-up PCB millimeters. This
is a display coupon, not the source board or a manufacturing footprint."""
import json, sys, os, math, gzip, hashlib
from pathlib import Path
import pcbnew as p

ERR = 4000  # 4 micrometres maximum chordal approximation on artwork
def poly_points(chain):
    points=[[round(q.x/1e6,5),round(-q.y/1e6,5)] for q in chain.CPoints()]
    if points and points[0]==points[-1]: points.pop()
    return points

def shapes(polys):
    return [dict(outline=poly_points(polys.COutline(i)), holes=[poly_points(polys.CHole(i,j)) for j in range(polys.HoleCount(i))]) for i in range(polys.OutlineCount()) if polys.COutline(i).PointCount()>=3]

def pad_layer(q,cu,mask,drill):
    if not q.IsOnLayer(cu) or not q.IsOnLayer(mask) or q.GetAttribute()==p.PAD_ATTRIB_NPTH: return []
    poly=p.SHAPE_POLY_SET()
    q.TransformShapeToPolygon(poly,cu,0,ERR,p.ERROR_INSIDE)
    expansion=q.GetSolderMaskExpansion(mask)
    if expansion<0:
        masked=p.SHAPE_POLY_SET()
        q.TransformShapeToPolygon(masked,cu,expansion,ERR,p.ERROR_INSIDE)
        poly.BooleanIntersection(masked)
    if drill.OutlineCount(): poly.BooleanSubtract(drill)
    return shapes(poly)

def vector(v): return [round(a,8) for a in (v.x,v.y,v.z)]
def run(repo,out,manifest,boardmeta):
    plugin=p.PCB_IO_MGR.FindPlugin(p.PCB_IO_MGR.ALTIUM_DESIGNER)
    out.mkdir(parents=True,exist_ok=True)
    records={}
    for fid,src in sorted(manifest.items()):
        f=plugin.FootprintLoad(str(repo/src['library']), src['ref'])
        if f is None: raise ValueError(f"No KiCad footprint: {src}")
        if f.GetOrientationDegrees()!=0 or f.GetPosition()!=p.VECTOR2I(0,0):
            raise ValueError(f"Unexpected footprint transform: {src}")
        padtop=[]; padbot=[]; holes=[]; silk=[]; bottom_silk=[]
        for q in f.Pads():
            drill=p.SHAPE_POLY_SET()
            q.TransformHoleToPolygon(drill,0,ERR,p.ERROR_INSIDE)
            holes.extend(shapes(drill))
            padtop.extend(pad_layer(q,p.F_Cu,p.F_Mask,drill))
            padbot.extend(pad_layer(q,p.B_Cu,p.B_Mask,drill))
        edge_markers=0
        for g in f.GraphicalItems():
            if g.GetLayer()==p.Edge_Cuts: edge_markers+=1
            if g.GetLayer() not in (p.F_SilkS,p.B_SilkS) or not isinstance(g,p.PCB_SHAPE): continue
            poly=p.SHAPE_POLY_SET()
            g.TransformShapeToPolygon(poly,g.GetLayer(),0,ERR,p.ERROR_INSIDE)
            (silk if g.GetLayer()==p.F_SilkS else bottom_silk).extend(shapes(poly))
        geometry=[pt for group in (padtop,padbot,holes,silk,bottom_silk) for region in group for pt in region['outline']]
        if not geometry:
            bb=f.GetBoundingBox(False,False)  # masked copper (e.g. a net tie) still sizes the coupon
            geometry=[[bb.GetLeft()/1e6,-bb.GetTop()/1e6],[bb.GetRight()/1e6,-bb.GetBottom()/1e6]]
        xs,ys=zip(*geometry); span=max(max(xs)-min(xs),max(ys)-min(ys)); gap=max(.6,min(2.4,.15*span))
        bounds=[round(min(xs)-gap,5),round(min(ys)-gap,5),round(max(xs)+gap,5),round(max(ys)+gap,5)]
        d=dict(schemaVersion=1,units='mm',type='illustrative-coupon',thicknessMm=1.6,bounds=bounds,holes=holes,topPads=padtop,bottomPads=padbot,topSilk=silk,bottomSilk=bottom_silk)
        body=json.dumps(d,separators=(',',':'),allow_nan=False).encode()
        (out/(fid+'.json.gz')).write_bytes(gzip.compress(body,compresslevel=5,mtime=0))
        ms=[{'file':str(m.m_Filename),'offsetMm':vector(m.m_Offset),'rotationFileDeg':vector(m.m_Rotation),'scale':vector(m.m_Scale),'opacity':round(m.m_Opacity,5),'show':bool(m.m_Show)} for m in f.Models()]
        records[fid]={'placements':ms,'board':{'url':f'assets/boards/{fid}.json.gz','sha256':hashlib.sha256(body).hexdigest(),'byteLength':len(body),'thicknessMm':1.6,'bounds':bounds,'padCount':len(list(f.Pads())),'drillCount':len(holes),'edgeMarkers':edge_markers,'kind':'illustrative-coupon'}}
    boardmeta.write_text(json.dumps(records,separators=(',',':')))
if __name__=='__main__':
    repo,artifact,manifest,boardmeta=map(Path,sys.argv[1:])
    run(repo,artifact,json.loads(manifest.read_text()),boardmeta)
