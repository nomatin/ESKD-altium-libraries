"""Original nominal Yageo RC_L mechanical proxy; no external CAD input.
Source YAGEO_RC_L.pdf p4 Fig9/Table1 V14 Nov14 2025.
Terminal wrap thickness and substrate inset illustrative, not manufacturer-specific.
"""
from pathlib import Path
import cadquery as cq
out=Path(__file__).resolve().parent
models=[('Yageo_RC0603_nominal_proxy',1.60,.80,.45,.25,.25),('Yageo_RC0805_nominal_proxy',2.00,1.25,.50,.35,.35)]
for name,L,W,H,I1,I2 in models:
 t=.03
 def box(x0,x1,y0,y1,z0,z1):
  return cq.Workplane('XY').box(x1-x0,y1-y0,z1-z0,centered=(True,True,False)).translate(((x0+x1)/2,(y0+y1)/2,z0))
 top=box(L/2-I2,L/2,-W/2,W/2,H-t,H)
 bottom=box(L/2-I1,L/2,-W/2,W/2,0,t)
 end=box(L/2-t,L/2,-W/2,W/2,0,H)
 right=top.union(bottom).union(end);left=right.mirror('YZ')
 core=box(-L/2+t,L/2-t,-W/2,W/2,t,H).cut(right).cut(left)
 for q in (right,left,core):assert q.val().isValid()
 assembly=cq.Assembly(name=name)
 assembly.add(core,name='Nominal_body_and_overcoat',color=cq.Color(.15,.16,.17))
 assembly.add(left,name='Terminal1_wrap_nominal',color=cq.Color(.76,.77,.78))
 assembly.add(right,name='Terminal2_wrap_nominal',color=cq.Color(.76,.77,.78))
 assembly.save(str(out/(name+'.step')),exportType='STEP')
