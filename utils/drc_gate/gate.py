#!/usr/bin/python3
"""Read-only KiCad fixture gate, per-shard uncapped results and exact polygons.
Run via run.sh with /usr/bin/python3 pcbnew. Do not write to repository.
"""
import argparse,collections,hashlib,json,math,os,pathlib,re,subprocess,sys,traceback
import pcbnew as p

P=pathlib.Path(__file__).parent
profile=json.loads((P/'profile.json').read_text())['rules_mm']
mm=p.FromMM; to=p.ToMM; TOL=mm(.000005); ERR=mm(.0005)
vec=lambda x,y:p.VECTOR2I(mm(x),mm(y))
attr={p.PAD_ATTRIB_SMD:'SMD',p.PAD_ATTRIB_PTH:'PTH',p.PAD_ATTRIB_NPTH:'NPTH',p.PAD_ATTRIB_CONN:'CONN'}
slayers=[(p.F_Cu,p.F_Mask,p.F_Paste,p.F_SilkS,'Top'),(p.B_Cu,p.B_Mask,p.B_Paste,p.B_SilkS,'Bottom')]
plug=p.PCB_IO_MGR.FindPlugin(p.PCB_IO_MGR.ALTIUM_DESIGNER)
arg=argparse.ArgumentParser();arg.add_argument('inventory');arg.add_argument('output');arg.add_argument('--layers',type=int,choices=[2,4],required=True);arg.add_argument('--mode',choices=['active','unused'],required=True);arg.add_argument('--budget',type=int,default=125);arg.add_argument('--selftest',action='store_true');arg.add_argument('--paste-selftest',action='store_true');a=arg.parse_args()
data=json.loads(pathlib.Path(a.inventory).read_text());root=pathlib.Path(data['source']);out=pathlib.Path(a.output);out.mkdir(parents=True,exist_ok=True)
layer_count=a.layers; rules=profile[str(layer_count)]
active={(d['lib'],d['name']):d['ids'] for d in data['active']}
wanted=set(); errors=[]; geometry=[]; meta=[]; all_raw=[]; caps=[]; shardstats=[]; notes=[]; counts=collections.Counter(); refmap={}; board_dir=out/'boards';board_dir.mkdir(exist_ok=True)
def record(ref,code,**kw):
 m=refmap[ref];geometry.append({'key':[m['lib'],m['name']],'ref':ref,'code':code,**kw})
def bb(poly):
 x=poly.BBox();return x.GetLeft(),x.GetTop(),x.GetRight(),x.GetBottom()
def close_bbox(a,b,dist):
 return not(a[2]+dist<b[0] or b[2]+dist<a[0] or a[3]+dist<b[1] or b[3]+dist<a[1])
def dist_lt(a,b,maximum):
 if a.Collide(b,0):return 0.
 if not a.Collide(b,maximum):return None
 lo,hi=0,maximum
 while hi-lo>mm(.0001):
  m=(lo+hi)//2
  if a.Collide(b,m):hi=m
  else:lo=m
 return to(hi)
def ppoly(q,l,m=0):
 ps=p.SHAPE_POLY_SET();q.TransformShapeToPolygon(ps,l,m,ERR,p.ERROR_OUTSIDE);return ps
def gpoly(g,l):
 ps=p.SHAPE_POLY_SET();g.TransformShapeToPolygon(ps,l,0,ERR,p.ERROR_OUTSIDE);return ps
def pcb(name):
 b=p.BOARD();b.SetCopperLayerCount(layer_count); d=b.GetDesignSettings();d.m_MinClearance=mm(rules['general_copper']);d.m_SolderMaskExpansion=0;d.m_SolderMaskMinWidth=mm(profile['mask_bridge']);d.m_SolderMaskToCopperClearance=mm(profile['mask_to_foreign_copper_screen']);d.m_AllowSoldermaskBridgesInFPs=False;d.m_SilkClearance=mm(profile['silk_gap']);d.m_MinSilkTextHeight=mm(profile['silk_text_height']);d.m_MinSilkTextThickness=mm(profile['silk_stroke']);d.m_MinThroughDrill=mm(profile['pth_drill']);d.m_HoleToHoleMin=mm(profile['hole_to_hole']);d.m_HoleClearance=mm(profile['hole_clearance_screen']);d.m_ViasMinAnnularWidth=mm(rules['pth_annular']);d.m_CopperEdgeClearance=mm(profile['routed_copper_edge']);return b
def settings(fn):
 # Installed template supplies version-correct schema. Explicit constraints override its defaults.
 template=pathlib.Path('/usr/share/kicad/template/Arduino_Mega/Arduino_Mega.kicad_pro')
 if not template.exists():raise RuntimeError('KiCad 10 template not found: '+str(template))
 j=json.loads(template.read_text()); ds=j['board']['design_settings'];r=ds['rules']
 r.update(min_clearance=rules['general_copper'],min_copper_edge_clearance=profile['routed_copper_edge'],min_hole_clearance=profile['hole_clearance_screen'],min_hole_to_hole=profile['hole_to_hole'],min_silk_clearance=profile['silk_gap'],min_text_height=profile['silk_text_height'],min_text_thickness=profile['silk_stroke'],min_through_hole_diameter=profile['pth_drill'],min_track_width=rules['general_copper'],min_via_annular_width=rules['pth_annular'],solder_mask_to_copper_clearance=profile['mask_to_foreign_copper_screen'],max_error=.001)
 ds['rule_severities'].update(unconnected_items='ignore',lib_footprint_issues='ignore',lib_footprint_mismatch='ignore',missing_courtyard='ignore',isolated_copper='ignore')
 j['net_settings']['classes'][0]['clearance']=rules['general_copper'];j['meta']['filename']=fn.with_suffix('.kicad_pro').name;j['sheets']=[];j['text_variables']={}
 fn.with_suffix('.kicad_pro').write_text(json.dumps(j,indent=2))
 fn.with_suffix('.kicad_dru').write_text(f'''(version 1)
(rule "JLC distinct SMD pad clearance"
 (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.Pad_Type == 'SMD' && B.Pad_Type == 'SMD'")
 (constraint clearance (min {profile['smd_copper']}mm)))
(rule "JLC PTH annular ring"
 (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'")
 (constraint annular_width (min {rules['pth_annular']}mm)))
''')
def pin_meta(pad,i):
 dr=pad.GetDrillSize();s=pad.GetSize();pos=pad.GetPosition()
 return dict(index=i,pad=pad.GetNumber(),attr=attr.get(pad.GetAttribute(),str(pad.GetAttribute())),drill=[to(dr.x),to(dr.y)],size=[to(s.x),to(s.y)],pos=[to(pos.x),to(pos.y)],drillshape=str(pad.GetDrillShape()),paste=[pad.IsOnLayer(p.F_Paste),pad.IsOnLayer(p.B_Paste)],mask=[pad.IsOnLayer(p.F_Mask),pad.IsOnLayer(p.B_Mask)],copper=[pad.IsOnLayer(p.F_Cu),pad.IsOnLayer(p.B_Cu)])
def supplement(fp):
 ref=fp.GetReference();pads=list(fp.Pads());gs=list(fp.GraphicalItems());counts['pads']+=len(pads);counts['footprints']+=1
 for i,q in enumerate(pads):
  m=pin_meta(q,i);typ=m['attr'];w,h=sorted(m['drill']);sx,sy=sorted(m['size'])
  if typ=='SMD':
   if sx<profile['smd_min_dimension']-1e-6: record(ref,'minimum_smd_pad_dimension',**m)
   if all(m['copper']):record(ref,'smd_both_copper_layers',**m)
   if not any(m['mask']):record(ref,'smd_no_mask_layer',**m)
   if not any(m['paste']):record(ref,'smd_no_paste_layer',**m)
  if typ in ('PTH','NPTH'):
   if w<=0: record(ref,'hole_missing_or_zero',**m);continue
   slot=q.GetDrillShape()==p.PAD_DRILL_SHAPE_OBLONG or h-w>1e-6
   if typ=='NPTH':
    if slot and w<profile['npth_slot']-1e-6:record(ref,'npth_slot_width',**m)
    elif not slot and w<profile['npth_drill']-1e-6:record(ref,'npth_drill_width',**m)
   elif typ=='PTH':
    if slot:
     if w<rules['pth_slot']-1e-6:record(ref,'pth_slot_width',**m)
     if h+1e-6<profile['pth_slot_ratio']*w:record(ref,'pth_slot_ratio',**m)
    elif w<profile['pth_drill']-1e-6:record(ref,'pth_drill_width',**m)
    elif w<profile['pth_drill_economical']-1e-6:record(ref,'pth_drill_cost_risk',**m)
  # Uncapped intent/invalid paste margins, no blanket suppression.
  if typ in ('SMD','PTH','NPTH'):
   for cl,ml,pl,sl,side in slayers:
    if q.IsOnLayer(pl):
     marg=q.GetSolderPasteMargin(pl)
     s=q.GetSize()
     if min(s.x+2*marg.x,s.y+2*marg.y)<=0:
      record(ref,'empty_paste_margin_'+typ.lower(),**m,side=side)
 # actual apertures include pad openings AND explicit mask/paste geometry.
 for cl,ml,pl,sl,side in slayers:
  mask=[];cu=[];paste_graphics=[];silk=[]
  for i,q in enumerate(pads):
   try:
    if q.IsOnLayer(cl) and q.GetAttribute()!=p.PAD_ATTRIB_NPTH:
     ps=ppoly(q,cl); 
     if ps.OutlineCount():cu.append((i,q,ps,bb(ps)))
    if q.IsOnLayer(ml):
     ps=ppoly(q,cl,q.GetSolderMaskExpansion(ml))
     if ps.OutlineCount():mask.append((i,q.GetNumber(),q.GetNetCode(),ps,bb(ps),'pad'))
   except Exception as e: record(ref,'polygon_error',pad=q.GetNumber(),detail=str(e))
  for gi,g in enumerate(gs):
   if not isinstance(g,(p.PCB_SHAPE,p.PCB_TEXT)):continue
   gl=g.GetLayer()
   if gl in (ml,pl):
    try:
     ps=gpoly(g,gl)
     if ps.OutlineCount():
      if gl==ml:mask.append((gi,'artwork',None,ps,bb(ps),'graphic'));counts['explicit_mask_graphics']+=1
      else:paste_graphics.append((gi,ps,bb(ps)));counts['explicit_paste_graphics']+=1
    except Exception as e: record(ref,'polygon_error',object=gi,detail=str(e))
   if gl!=sl:continue
   if isinstance(g,p.PCB_SHAPE):
    counts['silk_graphics']+=1; w=to(g.GetWidth())
    if 0<w<profile['silk_stroke']-1e-6:record(ref,'silk_graphic_width',object=gi,side=side,width=w)
   elif isinstance(g,p.PCB_TEXT):
    if not g.IsVisible() or not g.GetText().strip():continue
    ht=to(g.GetTextSize().y);tw=to(g.GetTextThickness())
    if ht<profile['silk_text_height']-1e-6:record(ref,'silk_text_height',object=gi,side=side,height=ht,text=g.GetText())
    if tw<profile['silk_stroke']-1e-6:record(ref,'silk_text_width',object=gi,side=side,width=tw,text=g.GetText())
   try:
    ps=gpoly(g,sl)
    if ps.OutlineCount():silk.append((gi,ps,bb(ps),isinstance(g,p.PCB_TEXT)))
   except Exception as e:record(ref,'polygon_error',object=gi,detail=str(e))
  for gi,ss,sb,istext in silk:
   near=[]
   for pi,pn,net,mp,mb,kind in mask:
    if not close_bbox(sb,mb,mm(profile['silk_gap'])):continue
    dst=dist_lt(ss,mp,mm(profile['silk_gap'])-TOL)
    if dst is not None:near.append((dst,pi,pn,kind))
   if near:
    near.sort();record(ref,'silk_to_open_mask',object=gi,side=side,distance=near[0][0],nearest=near[0][2],nearest_kind=near[0][3],pairs=len(near))
  # KiCad silk_overlap witness can choose different segment contacts. Deterministic
  # pairwise text/legend screen (exclude shape-shape intended line joins).
  for j,(gi,ss,sb,istext) in enumerate(silk):
   for qi,qs,qb,ot in silk[j+1:]:
    if not (istext or ot) or not close_bbox(sb,qb,mm(profile['silk_gap'])):continue
    dst=dist_lt(ss,qs,mm(profile['silk_gap'])-TOL)
    if dst is not None:record(ref,'silk_text_to_legend',side=side,object1=gi,object2=qi,distance=dst,role1='text' if istext else 'shape',role2='text' if ot else 'shape')
  for i,(pi,pn,net,mp,mb,kind) in enumerate(mask):
   for qi,qn,n2,mq,qb,k2 in mask[i+1:]:
    if not close_bbox(mb,qb,mm(profile['mask_bridge'])):continue
    dst=dist_lt(mp,mq,mm(profile['mask_bridge'])-TOL)
    if dst is not None:record(ref,'mask_opening_gap',side=side,pad1=pn,pad2=qn,index1=pi,index2=qi,kind1=kind,kind2=k2,distance=dst,relation='same_net' if net is not None and net==n2 else 'different_net' if net is not None and n2 is not None else 'artwork')
  # New screen: opening to unrelated copper. JLC .09 refers to traces; using pads as conservative fixture proxy.
  for pi,pn,net,mp,mb,kind in mask:
   if net is None:continue
   for qi,q,cp,cb in cu:
    if q.GetNetCode()==net or not close_bbox(mb,cb,mm(profile['mask_to_foreign_copper_screen'])):continue
    dst=dist_lt(mp,cp,mm(profile['mask_to_foreign_copper_screen'])-TOL)
    if dst is not None:record(ref,'mask_to_foreign_copper_screen',side=side,pad1=pn,pad2=q.GetNumber(),index1=pi,index2=qi,distance=dst)
  # Complete same-footprint different-net pad-pair geometry (uncapped). No routes.
  for j,(i,q,cp,cb) in enumerate(cu):
   for k,r,rp,rb in cu[j+1:]:
    if q.GetNetCode()==r.GetNetCode():continue
    if fp.IsNetTie() and q.SharesNetTieGroup(r):continue
    smd=q.GetAttribute()==p.PAD_ATTRIB_SMD and r.GetAttribute()==p.PAD_ATTRIB_SMD
    lim=profile['smd_copper'] if smd else rules['general_copper']
    if not close_bbox(cb,rb,mm(lim)):continue
    dst=dist_lt(cp,rp,mm(lim)-TOL)
    if dst is not None:record(ref,'smd_copper_gap' if smd else 'general_copper_gap',side=side,pad1=q.GetNumber(),pad2=r.GetNumber(),index1=i,index2=k,distance=dst)
  # Physical stencil graphics may supply all paste for a pad whose automatic
  # pad aperture is intentionally disabled. Require positive-area intersection
  # (mere point/edge contact does NOT prove a stencil opening). Keep raw empty
  # automatic margin marker, separately record explicit window geometry.
  for i,q,cp,cb in cu:
   if q.GetAttribute()!=p.PAD_ATTRIB_SMD:continue
   has=False; m=None
   if q.IsOnLayer(pl):
    s=q.GetSize();m=q.GetSolderPasteMargin(pl)
    has=min(s.x+2*m.x,s.y+2*m.y)>0
   touching=[];manual=None;overlap_area=0.;carea=abs(cp.Area())/1e12
   for gi,gp,gb in paste_graphics:
    if not close_bbox(cb,gb,0):continue
    ix=p.SHAPE_POLY_SET(cp);ix.BooleanIntersection(gp);area=abs(ix.Area())/1e12
    if area<=1e-8:continue
    touching.append(gi)
    if manual is None:manual=p.SHAPE_POLY_SET(gp)
    else:manual.BooleanAdd(gp)
   if manual is not None:
    ix=p.SHAPE_POLY_SET(cp);ix.BooleanIntersection(manual);overlap_area=abs(ix.Area())/1e12
   details={'pad':q.GetNumber(),'index':i,'side':side,'copper_area_mm2':round(carea,6),'manual_graphic_ids':touching,'manual_overlap_mm2':round(overlap_area,6),'manual_overlap_fraction':round(overlap_area/carea,6) if carea else None}
   if not has:
    record(ref,'smd_explicit_paste_aperture' if overlap_area>1e-8 else 'smd_no_actual_paste_aperture',**details)
    if carea and 0<overlap_area/carea<.05:record(ref,'smd_paste_tiny_overlap_screen',**details)
   elif manual is not None:
    # BOTH modes produce apertures in a real Gerber; their union may enlarge
    # stencil windows. Flag for review, not automatic defect or double deposition.
    if m is not None and m.x==m.y:
     auto=ppoly(q,cl,m.x);autoarea=abs(auto.Area())/1e12
     union=p.SHAPE_POLY_SET(manual);union.BooleanAdd(auto)
     details.update({'automatic_area_mm2':round(autoarea,6),'manual_window_union_mm2':round(abs(manual.Area())/1e12,6),'combined_union_mm2':round(abs(union.Area())/1e12,6),'scalar_margin_model':True})
    else:details['scalar_margin_model']=False
    record(ref,'smd_automatic_and_explicit_paste_overlap',**details)
 # Explicit inner copper geometry checks (4L), including distinct nets. Not planes.
 if layer_count==4:
  for cl in (p.In1_Cu,p.In2_Cu):
   pp=[]
   for i,q in enumerate(pads):
    if q.GetAttribute()!=p.PAD_ATTRIB_NPTH and q.IsOnLayer(cl):
     try:
      ps=ppoly(q,cl); 
      if ps.OutlineCount():pp.append((i,q,ps,bb(ps)))
     except Exception as e:record(ref,'polygon_error',pad=q.GetNumber(),detail=str(e))
   for j,(i,q,cp,cb) in enumerate(pp):
    for k,r,rp,rb in pp[j+1:]:
     if q.GetNetCode()==r.GetNetCode():continue
     if fp.IsNetTie() and q.SharesNetTieGroup(r):continue
     lim=rules['general_copper']
     if not close_bbox(cb,rb,mm(lim)):continue
     dst=dist_lt(cp,rp,mm(lim)-TOL)
     if dst is not None:record(ref,'inner_copper_gap',layer=int(cl),pad1=q.GetNumber(),pad2=r.GetNumber(),index1=i,index2=k,distance=dst)
   # Separate conservative inner pad-hole screen on unrelated copper. This is absent on 2L.
   for i,q in enumerate(pads):
    if q.GetAttribute()!=p.PAD_ATTRIB_PTH or not q.HasDrilledHole():continue
    try:
     hs=q.GetEffectiveHoleShape()
     if not hs:continue
     hb=bb(hs)
     for k,r,rp,rb in pp:
      if q.GetNetCode()==r.GetNetCode() or not close_bbox(hb,rb,mm(profile['inner_pth_hole_to_foreign_copper_screen'])):continue
      dst=dist_lt(rp,hs,mm(profile['inner_pth_hole_to_foreign_copper_screen'])-TOL)
      if dst is not None:record(ref,'inner_pth_hole_to_foreign_copper_screen',layer=int(cl),pad1=q.GetNumber(),pad2=r.GetNumber(),index1=i,index2=k,distance=dst)
    except Exception as e:record(ref,'polygon_error',pad=q.GetNumber(),detail=str(e))

# Inventory every source library and assign stable identity independent of board packing/order.
keys=[]
for lib in sorted(root.joinpath('Footprints').rglob('*.PcbLib')):
 rel=lib.relative_to(root).as_posix()
 try:
  names=list(plug.footprintPyEnumerate(str(lib),True))
  if len(set(names))!=len(names):errors.append({'lib':rel,'error':'duplicate importer names'})
  for n in sorted(set(names)):keys.append((rel,n))
 except Exception as e:errors.append({'lib':rel,'error':str(e)})
allkeys=set(keys)
if set(active)-allkeys:errors.append({'missing_catalog_footprint':sorted(set(active)-allkeys)})
selected=[k for k in keys if (k in active)==(a.mode=='active')]
if a.selftest or a.paste_selftest:
 selected=[('_synthetic_','paste_windows' if a.paste_selftest else 'intentional_violations')]
 allkeys=set(selected);errors=[]

for i,k in enumerate(selected):refmap[f'X{i+1:04d}']={'lib':k[0],'name':k[1],'ids':active.get(k,[])}
rev={(x['lib'],x['name']):r for r,x in refmap.items()}

def synthetic():
 b=pcb('synthetic');f=p.FOOTPRINT(b)
 for i,(x,y,px,py,dx,dy,typ,paste) in enumerate([(0,0,.9,.9,0,0,p.PAD_ATTRIB_SMD,True),(.98,0,.9,.9,0,0,p.PAD_ATTRIB_SMD,False),(3,0,.6,.9,.4,.7,p.PAD_ATTRIB_PTH,False),(5,0,.3,.3,.3,.3,p.PAD_ATTRIB_NPTH,False)],1):
  q=p.PAD(f);q.SetNumber(str(i));q.SetAttribute(typ);q.SetSize(vec(px,py));q.SetPosition(vec(x,y));q.SetShape(p.PAD_SHAPE_RECT if typ==p.PAD_ATTRIB_SMD else p.PAD_SHAPE_OVAL if dx!=dy else p.PAD_SHAPE_CIRCLE)
  if typ==p.PAD_ATTRIB_SMD:
   ls=p.LSET();ls.AddLayer(p.F_Cu);ls.AddLayer(p.F_Mask)
   if paste:ls.AddLayer(p.F_Paste)
   q.SetLayerSet(ls);q.SetLocalSolderMaskMargin(mm(.02))
  else:
   q.SetDrillSize(vec(dx,dy));q.SetDrillShape(p.PAD_DRILL_SHAPE_OBLONG if dx!=dy else p.PAD_DRILL_SHAPE_CIRCLE);q.SetLayerSet(q.PTHMask() if typ==p.PAD_ATTRIB_PTH else q.UnplatedHoleMask())
  f.Add(q)
 g=p.PCB_SHAPE(f);g.SetShape(p.SHAPE_T_SEGMENT);g.SetStart(vec(-.4,.4));g.SetEnd(vec(.4,.4));g.SetWidth(mm(.1));g.SetLayer(p.F_SilkS);f.Add(g)
 # separate isolated mask artwork and nearby silk; must be checked as actual opening.
 m=p.PCB_SHAPE(f);m.SetShape(p.SHAPE_T_SEGMENT);m.SetStart(vec(6,0));m.SetEnd(vec(6.5,0));m.SetWidth(mm(.2));m.SetLayer(p.F_Mask);f.Add(m)
 g=p.PCB_SHAPE(f);g.SetShape(p.SHAPE_T_SEGMENT);g.SetStart(vec(6,.25));g.SetEnd(vec(6.5,.25));g.SetWidth(mm(.15));g.SetLayer(p.F_SilkS);f.Add(g)
 t=p.PCB_TEXT(f);t.SetText('X1');t.SetTextSize(vec(1,1));t.SetTextThickness(mm(.15));t.SetPosition(vec(6.25,.25));t.SetLayer(p.F_SilkS);f.Add(t)
 return f
def paste_synthetic():
 b=pcb('paste_synthetic');f=p.FOOTPRINT(b)
 for i,x in enumerate((0.,2.,4.),1):
  q=p.PAD(f);q.SetNumber(str(i));q.SetAttribute(p.PAD_ATTRIB_SMD);q.SetSize(vec(1.5,.4));q.SetPosition(vec(x,0));q.SetShape(p.PAD_SHAPE_OVAL)
  ls=p.LSET();ls.AddLayer(p.F_Cu);ls.AddLayer(p.F_Paste);ls.AddLayer(p.F_Mask);q.SetLayerSet(ls)
  q.SetLocalSolderPasteMargin(mm(-1 if i in (1,2) else -.0508));f.Add(q)
  if i in (1,3):
   g=p.PCB_SHAPE(f);g.SetShape(p.SHAPE_T_RECT);g.SetStart(vec(x-.6,-.15));g.SetEnd(vec(x+.6,.15));g.SetFilled(True);g.SetWidth(0);g.SetLayer(p.F_Paste);f.Add(g)
 # Tiny explicit window touching copper pad2 only at one corner; no positive area.
 g=p.PCB_SHAPE(f);g.SetShape(p.SHAPE_T_RECT);g.SetStart(vec(2.75,.2));g.SetEnd(vec(2.85,.3));g.SetFilled(True);g.SetWidth(0);g.SetLayer(p.F_Paste);f.Add(g)
 return f
def load(k):
 lib,name=k
 if a.paste_selftest:return paste_synthetic()
 if a.selftest:return synthetic()
 fp=plug.FootprintLoad(str(root/lib),name)
 if not fp:raise RuntimeError('null footprint')
 return fp

def build(batch,tag,do_supplement=True):
 b=pcb(tag);x=y=5.;row=0.;widthmax=0.;ref_locations={};fp_count=0;pad_count=0
 for k in batch:
  ref=rev[k]
  try:
   fp=load(k);fp.SetReference(ref);fp.SetValue(k[1]);fp.SetFPIDAsString('audit:'+k[1])
   # Ref/value position is board-specific; capture original template attributes separately.
   if do_supplement:
    notes.append({'key':list(k),'reference_template':{'text':fp.Reference().GetText(),'height':to(fp.Reference().GetTextSize().y),'stroke':to(fp.Reference().GetTextThickness()),'visible':fp.Reference().IsVisible(),'layer':fp.Reference().GetLayerName()},'imported_kicad_courtyard_graphics':sum(g.GetLayer() in (p.F_CrtYd,p.B_CrtYd) for g in fp.GraphicalItems())})
   fp.Reference().SetVisible(False);fp.Value().SetVisible(False)
   for g in fp.GraphicalItems():
    if isinstance(g,p.PCB_TEXT) and g.GetLayer() in (p.F_SilkS,p.B_SilkS) and g.GetText() in ('${REFERENCE}','${VALUE}'):
     # Synthetic X0001 fixture IDs are deliberately long; evaluate representative
     # short text without hiding the label, and retain source template metadata.
     token=g.GetText();short='X1' if token=='${REFERENCE}' else 'V1'
     if do_supplement:notes.append({'key':list(k),'dynamic_silk_token':token,'tested_short_text':short,'source_position':[to(g.GetPosition().x),to(g.GetPosition().y)],'height':to(g.GetTextSize().y),'stroke':to(g.GetTextThickness()),'layer':g.GetLayerName()})
     g.SetText(short)
   # Keep original Edge_Cuts metadata separately. A common outer rectangle cannot represent individual component cutouts.
   for g in fp.GraphicalItems():
    if g.GetLayer()==p.Edge_Cuts:
     if do_supplement:notes.append({'key':list(k),'edge_cut_fixture_relocated':True,'bbox':[to(g.GetBoundingBox().GetLeft()),to(g.GetBoundingBox().GetTop()),to(g.GetBoundingBox().GetRight()),to(g.GetBoundingBox().GetBottom())]})
     g.SetLayer(p.Dwgs_User)
   # 3D models are irrelevant to DRC; clear fixture references only. Source bytes untouched.
   fp.Models().clear()
   bbx=fp.GetBoundingBox(False,False);w=to(bbx.GetWidth());h=to(bbx.GetHeight())
   if x+w>300 and x>5:y+=row+4;x=5.;row=0.
   fp.SetPosition(fp.GetPosition()+vec(x-to(bbx.GetLeft()),y-to(bbx.GetTop())));b.Add(fp)
   origin=fp.GetPosition();ref_locations[ref]=[to(origin.x),to(origin.y)]
   if k[1]=='NetTie_2_Top_1x0.5mm' and not fp.IsNetTie():fp.AddNetTiePadGroup('1,2')
   nmap={}
   for i,q in enumerate(fp.Pads()):
    key=q.GetNumber() or f'_anonymous_{i}'
    if q.GetAttribute()!=p.PAD_ATTRIB_NPTH and q.IsOnCopperLayer():
     if key not in nmap:
      n=p.NETINFO_ITEM(b,ref+'_'+key);b.Add(n);nmap[key]=n
     q.SetNet(nmap[key])
   if do_supplement:
    supplement(fp)
   fp_count+=1;pad_count+=len(list(fp.Pads()));row=max(row,h);x+=w+4;widthmax=max(widthmax,x+1)
  except Exception as e:
   errors.append({'key':list(k),'tag':tag,'error':str(e),'trace':traceback.format_exc()})
 height=y+row+5
 if not fp_count:return None
 for g1,g2 in [((0,0),(widthmax,0)),((widthmax,0),(widthmax,height)),((widthmax,height),(0,height)),((0,height),(0,0))]:
  s=p.PCB_SHAPE(b);s.SetShape(p.SHAPE_T_SEGMENT);s.SetStart(vec(*g1));s.SetEnd(vec(*g2));s.SetLayer(p.Edge_Cuts);s.SetWidth(mm(.05));b.Add(s)
 b.BuildConnectivity();fn=board_dir/(tag+'.kicad_pcb');p.SaveBoard(str(fn),b);settings(fn)
 rawfn=fn.with_suffix('.drc.json');logfn=fn.with_suffix('.log')
 with logfn.open('w') as log:
  cp=subprocess.run(['kicad-cli','pcb','drc','--format','json','--output',str(rawfn),str(fn)],stdout=log,stderr=subprocess.STDOUT)
 if cp.returncode!=0 or not rawfn.exists():
  errors.append({'tag':tag,'error':'CLI failure','exit':cp.returncode})
  return None
 raw=json.loads(rawfn.read_text());stat=collections.Counter(v['type'] for v in raw['violations'])
 return {'tag':tag,'footprints':fp_count,'pads':pad_count,'rule_counts':dict(stat),'count':len(raw['violations']),'unconnected':len(raw.get('unconnected_items',[])),'file':str(rawfn.relative_to(out)),'raw':raw,'ref_locations':ref_locations}
def add_result(batch,tag,do_supplement=True):
 result=build(batch,tag,do_supplement)
 if result is None:return
 cap=[k for k,v in result['rule_counts'].items() if v>=199]
 if cap and len(batch)>1:
  # retain raw capped diagnostic result; do not aggregate it with uncapped children.
  caps.append({'tag':tag,'rule_counts':result['rule_counts'],'split_into':2})
  mid=len(batch)//2
  add_result(batch[:mid],tag+'a',False);add_result(batch[mid:],tag+'b',False)
  return
 if cap:
  errors.append({'tag':tag,'key':list(batch[0]),'error':'one-footprint DRC marker count hit conservative cap; cannot claim exhaustive native DRC','rules':cap})
 else:
  shardstats.append({k:v for k,v in result.items() if k not in ('raw','ref_locations')})
 raw=result['raw'];loc=result['ref_locations']
 for v in raw['violations']:
  # Stable footprint identities; keep complete raw payload and per-shard location.
  refs=sorted(set(re.findall(r'X\d{4}',str(v.get('items',[]))))&set(refmap))
  rel=[]
  for it in v.get('items',[]):
   desc=it.get('description','');r=next((x for x in refs if x in desc),None);pos=it.get('pos')
   relpos=[round(pos['x']-loc[r][0],3),round(pos['y']-loc[r][1],3)] if pos and r in loc else None
   rel.append({'description':re.sub(r'X\d{4}','<REF>',desc),'pos_relative':relpos})
  all_raw.append({'type':v['type'],'severity':v['severity'],'description':v['description'],'key':[list((refmap[r]['lib'],refmap[r]['name'])) for r in refs], 'items':rel,'shard':tag})
  if len(refs)>1:errors.append({'tag':tag,'error':'cross-footprint marker; fixture packing not isolated','refs':refs})
 if raw.get('unconnected_items'):errors.append({'tag':tag,'error':'unexpected unconnected output despite fixture config'})
# Partition by pad budget, not only number of footprints; avoid the KiCad per-rule cap.
batch=[];weight=0;num=0
for k in selected:
 try:
  fp=load(k);n=len(list(fp.Pads()))
 except Exception as e:errors.append({'key':list(k),'error':str(e)});continue
 if batch and weight+n>a.budget:
  num+=1;add_result(batch,f'{a.mode}_{layer_count}L_{num:03d}');batch=[];weight=0
 batch.append(k);weight+=max(n,1)
if batch:num+=1;add_result(batch,f'{a.mode}_{layer_count}L_{num:03d}')
if counts['footprints']!=len(selected):errors.append({'error':'screen coverage mismatch','selected':len(selected),'screened':counts['footprints']})
summary={'mode':a.mode,'layers':layer_count,'source_footprints':len(allkeys),'selected':len(selected),'screened':dict(counts),'drc_categories':dict(collections.Counter(v['type'] for v in all_raw)),'supplement_categories':dict(collections.Counter(v['code'] for v in geometry)),'raw_markers':len(all_raw),'shards_final':len(shardstats),'split_caps':len(caps),'coverage_errors':errors,'input_sha256':data['sha256']}
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));(out/'raw.json').write_text(json.dumps(all_raw,ensure_ascii=False,indent=2));(out/'geometry.json').write_text(json.dumps(geometry,ensure_ascii=False,indent=2));(out/'shards.json').write_text(json.dumps({'shards':shardstats,'caps':caps},ensure_ascii=False,indent=2));(out/'fixture_notes.json').write_text(json.dumps(notes,ensure_ascii=False,indent=2))
print(a.mode,layer_count,summary['selected'],counts,summary['drc_categories'],summary['supplement_categories'],'cap splits',len(caps),'errors',len(errors),flush=True)
sys.exit(2 if errors else 0)
