#!/usr/bin/env python3
"""Independent assembly placement oracle: actual KiCad STEP export vs our
placement equation applied to source B-Rep, covering SMT/TH/multi-axis."""
import argparse, json, math, os, subprocess, tempfile
from pathlib import Path
from OCP.STEPControl import STEPControl_Reader
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.gp import gp_Trsf
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
HERE=Path(__file__).resolve().parents[1]
def read(path):
    r=STEPControl_Reader()
    if int(r.ReadFile(str(path)))!=1 or not r.TransferRoots():raise ValueError(f'STEP not readable: {path.name}')
    return r.OneShape()
def bounds(s):
    b=Bnd_Box();BRepBndLib.AddOptimal_s(s,b,False,False);return b.Get()
def transform(shape,t):
    # Independent explicit matrix, not Three.js Euler/Box3.
    a,b,c=map(math.radians,t['rotationDeg']);ca,sa,cb,sb,cc,sc=math.cos(a),math.sin(a),math.cos(b),math.sin(b),math.cos(c),math.sin(c)
    x,y,z=t['offsetMm'];out=gp_Trsf();out.SetValues(cc*cb,cc*sb*sa-sc*ca,cc*sb*ca+sc*sa,x, sc*cb,sc*sb*sa+cc*ca,sc*sb*ca-cc*sa,y, -sb,cb*sa,cb*ca,z)
    return BRepBuilderAPI_Transform(shape,out,False).Shape()
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--repo',type=Path,default=HERE.parent);a.add_argument('--dist',type=Path,default=HERE/'dist');a.add_argument('--report',type=Path);args=a.parse_args()
    with tempfile.TemporaryDirectory(prefix='catalog-3d-fixture-') as tmp:
        tmp=Path(tmp);env={**os.environ,'HOME':str(tmp),'XDG_CONFIG_HOME':str(tmp/'config'),'XDG_DATA_HOME':str(tmp/'data'),'XDG_CACHE_HOME':str(tmp/'cache')}
        subprocess.run([os.environ.get('KICAD_PYTHON','/usr/bin/python3'),str(HERE/'tests/fixture_3d_kicad.py'),str(args.repo.resolve()),str(args.dist.resolve()),str(tmp)],check=True,env=env)
        rows=[]
        for fid,mod in json.loads((tmp/'cases.json').read_text()).items():
            out=tmp/(fid+'-placed.step');subprocess.run(['kicad-cli','pcb','export','step','--force','--no-board-body','--user-origin','50x50mm','-o',str(out),str(tmp/(fid+'.kicad_pcb'))],env=env,check=True,stdout=subprocess.DEVNULL)
            exp=bounds(transform(read(tmp/(fid+'.step')),mod['models'][0]['transform']));actual=bounds(read(out));diff=[b-a for a,b in zip(exp,actual)]
            rows.append({'footprint':mod['ref'],'deltaBoundsMm':list(map(lambda v:round(v,8),diff))})
        datum=rows[0]['deltaBoundsMm'][2]
        for r in rows:
            err=max(abs(x-v) for x,v in zip(r['deltaBoundsMm'],[0,0,datum,0,0,datum]))
            if err>1e-4 or abs(datum-1.6)>.025:raise ValueError(f'Native export disagrees with placement: {r} (residual {err})')
            r['maxResidualMm']=round(err,8)
        report={'result':'pass','reference':'KiCad PCB STEP exports, top surface datum vs exporter absolute Z','exportDatumMm':datum,'cases':rows}
        if args.report:args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
        print(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
