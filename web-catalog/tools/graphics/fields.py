"""Catalog-only placement for visible auto-position-managed fields on overlap.
Does not alter native source library or text size, rotation, or horizontal position.
"""
import xml.etree.ElementTree as ET, copy, math
import fitz, numpy as np
from PIL import Image, ImageFilter
ET.register_namespace('','http://www.w3.org/2000/svg')
KINDS=('fill-path','stroke-path','fill-image','fill-text','stroke-text')
def _page(svg):
 data=ET.tostring(svg,encoding='utf-8') if not isinstance(svg,str) else svg.encode()
 a=fitz.open(stream=data,filetype='svg');pdf=fitz.open('pdf',a.convert_to_pdf());return pdf,pdf[0]
def _bounds(page):
 b=[fitz.Rect(v) for k,v in page.get_bboxlog() if k in KINDS]
 return b
def isolate(tree,fieldids,only=None):
 tree=copy.deepcopy(tree)
 for p in tree.iter():
  for g in list(p):
   ident=g.get('id')
   if ident in fieldids and ident!=only: p.remove(g)
   elif only is not None and g.tag.endswith('}g') and ident not in ('scene','DocumentMainGroup','DocumentItemsGroup',only) and not any(e.get('id')==only for e in g.iter()): p.remove(g)
   elif only is not None and ident!=only and g.tag.rsplit('}',1)[-1] in ('path','rect','circle','line','ellipse','polyline','polygon','image','text'):
    # only branch is kept via its enclosing g; don't delete glyph paths here.
    pass
 return tree
def only_field(tree,fieldid):
 t=copy.deepcopy(tree); chain={}
 for p in t.iter():
  for g in p:chain[g]=p
 field=next(e for e in t.iter() if e.get('id')==fieldid)
 current=field
 while current in chain:
  parent=chain[current]
  for child in list(parent):
   if child is not current:parent.remove(child)
  current=parent
 return t

def fix_fields(svg,lib,ref,p,m):
 s=lib.get_symbol(ref);fields={o.unique_id:o for o in s.objects if getattr(o,'name','').lower() in ('comment','designator') and not getattr(o,'is_hidden',True) and getattr(o,'unique_id',None)}
 if not fields:return svg,[]
 tree=ET.fromstring(svg);groups={e.get('id'):e for e in tree.iter() if e.get('id') in fields};fix=[]
 if not groups:return svg,fix
 geom=copy.deepcopy(tree)
 for parent in geom.iter():
  for child in list(parent):
   if child.get('id') in groups:parent.remove(child)
 gd,gp=_page(geom); geom_boxes=_bounds(gp)
 if not geom_boxes:return svg,fix
 gb=fitz.Rect(geom_boxes[0]);
 for b in geom_boxes[1:]:gb|=b
 vb=list(map(float,tree.get('viewBox').split()));sy=vb[3]/gp.rect.height
 # Native root fields only; label and pin records deliberately untouched.
 for uid,group in groups.items():
  obj=fields[uid]; fd,fp=_page(only_field(tree,uid));bb=_bounds(fp)
  if not bb:continue
  fieldbox=fitz.Rect(bb[0]);
  for b in bb[1:]:fieldbox|=b
  if not any((fieldbox & b).get_area()>0 for b in geom_boxes):continue
  # Test actual rendered ink, not just bounding-box overlap. Work in a local
  # padded crop at 4 px/pt for reproducible visual collision detection.
  pad=max(20,fieldbox.height*2);clip=fitz.Rect(fieldbox.x0-pad,fieldbox.y0-pad,fieldbox.x1+pad,fieldbox.y1+pad)&gp.rect
  mat=fitz.Matrix(4,4)
  def ink(page):
   q=page.get_pixmap(matrix=mat,clip=clip,colorspace=fitz.csGRAY,alpha=False);return np.frombuffer(q.samples,dtype=np.uint8).reshape(q.height,q.width)<180
  gm,fm=ink(gp),ink(fp)
  overlap=int(np.count_nonzero(gm&fm))
  if not overlap:continue
  if not getattr(obj,'auto_position',False):
   fix.append({'field':obj.name,'text':obj.text,'uid':uid,'status':'overlap retained: manual source position','overlap_px':overlap});continue
  # Move away from the graphic centre, preserving orientation and horizontal anchor.
  native_bounds=s.get_bounds(part_id=p,display_mode=m)
  centre=(native_bounds[1]+native_bounds[3])/2 if native_bounds else 0
  sign=1 if obj.location.y<centre or (obj.location.y==centre and obj.name.lower()=='comment') else -1
  # 10mil safety gap, mapped to raster pixels and expanded only around ink.
  radius=max(1,math.ceil(10/sy*4)); size=radius*2+1
  gm=np.array(Image.fromarray(gm.astype(np.uint8)*255).filter(ImageFilter.MaxFilter(size)))>0
  best=None
  for d in range(1,min(gm.shape[0]//2,int(pad*4)-1)):
   dy=sign*d; shifted=np.roll(fm,dy,axis=0)
   if dy>0:shifted[:dy,:]=False
   else:shifted[dy:,:]=False
   if shifted.sum()!=fm.sum():break
   if not np.any(gm&shifted):best=dy;break
  if best is None:
   fix.append({'field':obj.name,'text':obj.text,'uid':uid,'status':'unresolved overlap: keep source','overlap_px':overlap});continue
  delta=-best/4*sy
  group.set('transform',f'translate(0 {delta:.6f}) '+group.get('transform',''))
  fix.append({'field':obj.name,'text':obj.text,'uid':uid,'status':'catalog-only auto-position correction','dy_mil':delta,'overlap_px':overlap,'source_anchor_mil':[obj.location.x*10,obj.location.y*10]})
 return ET.tostring(tree,encoding='unicode') if any('dy_mil' in f for f in fix) else svg,fix

def fix_known_literal(svg,lib,ref,p,m):
 """One reviewed literal overflow caused by unavoidable IEC font substitute.
 Preserve column alignment of its three multiline labels, original size,
 text, vertical anchors and all physical source graphics.
 """
 if lib.filepath.name!='MY_LIB_IC_IEC.SchLib' or ref!='CDSOT23-SM712':return svg,[]
 tree=ET.fromstring(svg)
 ids=['TYPDCZPH','KBARYNAN','VAJKWSCA'];frame_id='XCRZOGHZ'
 groups={g.get('id'):g for g in tree.iter() if g.get('id') in ids+[frame_id]}
 if len(groups)!=4:return svg,[]  # changed source: never force an obsolete exception
 frd,frp=_page(only_field(tree,frame_id));frame_bounds=_bounds(frp);fb=fitz.Rect(frame_bounds[0])
 for b in frame_bounds[1:]:fb|=b
 vb=list(map(float,tree.get('viewBox').split()));sx=vb[2]/frp.rect.width
 # True native rect stroke is 10.4167mil. Confirm actual ink collision.
 _doc,lp=_page(only_field(tree,'KBARYNAN'));lb=_bounds(lp)[0]
 clip=(lb&fb)
 if not clip.get_area():return svg,[]
 def ink(page):
  q=page.get_pixmap(matrix=fitz.Matrix(5,5),clip=clip,colorspace=fitz.csGRAY,alpha=False);return np.frombuffer(q.samples,dtype=np.uint8).reshape(q.height,q.width)<180
 overlap=int(np.count_nonzero(ink(frp)&ink(lp)))
 if not overlap:return svg,[]
 right=fb.x1-(10.4167+10)/sx
 dx=(right-lb.x1)*sx
 if dx>=0:return svg,[]
 # All three labels share X=500mil in source; preserve that alignment.
 for uid in ids:
  g=groups[uid];g.set('transform',f'translate({dx:.6f} 0) '+g.get('transform',''))
 return ET.tostring(tree,encoding='unicode'),[{'status':'reviewed catalog-only literal column correction','field':'CDSOT23/TVS/-SM712','uids':ids,'dx_mil':dx,'overlap_px':overlap,'source_anchor_x_mil':500,'reason':'Verified glyph ink crossed right frame stroke using Arimo italic substitute; all three labels share source horizontal anchor, move together to retain alignment.'}]
