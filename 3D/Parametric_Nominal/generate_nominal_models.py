"""Original nominal mechanical proxies, not manufacturer CAD.
Dimensions are midpoints of explicit package drawing limits, except lead bend and
Nexperia body bottom clearance/chamfer/indicator are illustrative. No footprint edits.
Native Altium orientation: pin1 (-X,+Y), pin2(-X,-Y), pin3(+X,0), PCB z=0.
"""
import cadquery as cq
from pathlib import Path
out=Path(__file__).resolve().parent
models=[
dict(name='SOT23_Nexperia_nominal_proxy',L=2.90,W=1.30,H=1.00,span=2.30,pitch=1.90,b=.43,t=.12,body_bottom=.12,foot=.30,
     source='BZX84_Nexperia.pdf p10 Fig11 drawing 18-03-12, package SOT23 (TO-236AB); official Nexperia https://www.nexperia.com/packages/SOT23.html'),
dict(name='Micro3_Infineon_nominal_proxy',L=2.92,W=1.30,H=1.005,span=2.37,pitch=1.90,b=.40,t=.14,body_bottom=.055,foot=.50,
     source='Infineon_IRLML0060_Rev-2016-12-20.pdf pg8; PG-SOT23-3-901 official https://www.infineon.com/package/PG-SOT23-3-901'),
]
for v in models:
 name=v['name'];L,W,H,span,pitch,b,t,bb,foot=[v[k]for k in ('L','W','H','span','pitch','b','t','body_bottom','foot')]
 # Molded package draft/chamfer is an illustrative small corner break. Overall
 # nominal length, width, max height and nominal lead span are drawn explicitly.
 mold=cq.Workplane('XY').box(W,L,H-bb,centered=(True,True,False)).translate((0,0,bb))
 mold=mold.edges('|Z').chamfer(.04)
 # orientation mark for assembly; illustrative, no copyrighted/parasitic logo.
 mold=mold.faces('>Z').workplane(centerOption='CenterOfMass').center(-.38,.95).circle(.12).cutBlind(-.025)
 # Side-profile polygon models nominal projection of foot, lead thickness, approximate
 # bent transition. All external feet seat at z=0, flat section extends to toe.
 outer=span/2;inner=outer-foot;side=W/2
 top=.43
 xshoulder=max(side+.035,inner-.06)
 xflat=inner+.05
 pts=[(side,top),(xshoulder,top),(xflat,t),(outer,t),(outer,0),(inner,0),(side,top-t)]
 assert inner>side
 asm=cq.Assembly(name=name)
 asm.add(mold,name='Mold_body_nominal',color=cq.Color(.15,.16,.18))
 for pin,side_sign,y in [(1,-1,pitch/2),(2,-1,-pitch/2),(3,1,0)]:
  profile=[(side_sign*x,z)for x,z in pts]
  lead=cq.Workplane('XZ',origin=(0,y+b/2,0)).polyline(profile).close().extrude(b)
  assert lead.val().isValid()
  asm.add(lead,name=f'Lead_{pin}_nominal',color=cq.Color(.74,.75,.77))
 asm.save(str(out/(name+'.step')),exportType='STEP')
 print(name,v)
