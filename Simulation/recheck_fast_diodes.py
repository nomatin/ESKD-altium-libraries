#!/usr/bin/env python3
"""Replay source-defined fast switching 1N4148W/WS, BAS16, BAV70/99 fixtures.
Vishay p2: IF10mA, VR6V, RL100Ω, IR measurement 1mA; NXP/Nexperia
BAS16 p6 / BAV70/99: IF=IR=10mA, RL100Ω, IR meas1mA. No MixedSim.
"""
import argparse,pathlib,subprocess,tempfile,json,re,hashlib
a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);a.add_argument('--ngspice',default='ngspice');a.add_argument('--output',type=pathlib.Path,required=True);o=a.parse_args();R=o.root.resolve()
j=json.loads((R/'Simulation/Diodes/Tests/extended_fast_recovery.json').read_text())
models='\n'.join(f'.include "{(R/"Simulation/Diodes/Tests"/x).resolve()}"' for x in j['models'])
deck='\n'.join(l for l in j['spice'].splitlines() if not l.startswith(('.OPTIONS','.TRAN','.PLOT','.END','*')))
sig=[x['trigger']['signal'] for x in j['measurements']];assert len(sig)==7
with tempfile.TemporaryDirectory() as t0:
 t=pathlib.Path(t0);p=t/'x.cir';data=t/'data'
 p.write_text(f'fast recovery\n{models}\n.temp 25\n.options reltol=1e-8 abstol=1e-14 method=gear\n{deck}\n.control\ntran 5p 110n 99n 5p\nset wr_singlescale\nset numdgt=16\nwrdata {data} '+' '.join(sig)+'\nquit\n.endc\n.end\n')
 pr=subprocess.run([o.ngspice,'-n','-b',str(p)],capture_output=True,text=True,timeout=60)
 if pr.returncode or not data.exists() or 'timestep too small' in (pr.stdout+pr.stderr).lower():raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
 vs=[list(map(float,x.split())) for x in data.read_text().splitlines()]
 out=[]
 for k,key in enumerate(sig,1):
  t=[]
  for level,fall in [(0,True),(-.001,False)]:
   for q,r in zip(vs,vs[1:]):
    i1,i2=q[k],r[k]
    if (i1>=level>i2 if fall else i1<=level<i2):
     t.append(q[0]+(r[0]-q[0])*(level-i1)/(i2-i1));break
  rr=(t[1]-t[0])*1e9;ir=-min(v[k] for v in vs);ifwd=vs[0][k]
  source_fixture_pass=abs(ifwd-.01)<.00001 and (k<=2 or abs(ir-.01)<.00001)
  out.append(dict(signal=key,trr_ns=rr,limit_ns=4,IF_A=ifwd,IRpeak_A=ir,source_fixture_pass=source_fixture_pass,passed=bool(source_fixture_pass and rr<=4)))
report=dict(engine='external ngspice CLI',method='same historical stimulus, finer 5ps step; source current/threshold criteria; Vishay uses 6V drive rather than fixed IRpeak',checks=len(out),passed=sum(x['passed'] for x in out),failed=[x for x in out if not x['passed']],results=out)
o.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(1 if report['failed'] else 0)
