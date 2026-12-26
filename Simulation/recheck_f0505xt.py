#!/usr/bin/env python3
"""F0505XT-1WR3 nominal electrical scenario, external ngspice CLI, no MixedSim.
MORNSUN F_XT-1WR3 A/9 p1 exact MPN efficiency, p2 input current, p3 load curve/ripple.
Source grouped typical conflict expressly not asserted simultaneously.
"""
import argparse,json,pathlib,subprocess,tempfile,hashlib,math
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--model',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path);p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
r=a.root.resolve();model=(a.model or r/'Simulation/Modules/F0505XT-1WR3.ckt').resolve()
def run(model,vin,iout,offset,tran=False):
 with tempfile.TemporaryDirectory() as tt:
  t=pathlib.Path(tt);f=t/'x.cir';o=t/'data'
  f.write_text(f'F0505XT source scenario\n.include "{model}"\n.temp 25\nV1 in 0 {vin}\nVret ret 0 {offset}\nX1 0 in ret out F0505XT_1WR3\nIout out ret {iout}\n.control\n'+('tran 10n 40u 10u 10n' if tran else 'op')+f'\nset wr_singlescale\nset numdgt=16\nwrdata {o} v(out,ret) i(v1) i(vret)\nquit\n.endc\n.end\n')
  pr=subprocess.run([a.ngspice,'-n','-b',str(f)],capture_output=True,text=True,timeout=60)
  if pr.returncode or not o.exists() or 'timestep too small' in (pr.stdout+pr.stderr).lower():raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
  return [list(map(float,x.split())) for x in o.read_text().splitlines()]
results=[]
for vin in (4.5,5,5.5):
 for i in (0,.02,.2):
  for offset in (-2,0,5):
   _,v,ii,ir=run(model,vin,i,offset)[0];ii=-ii;eta=v*i/(vin*ii)
   expected=1.058333333*vin-2.083333333*i
   current_expected=.008+(.23780487804878-.008)*i/.2
   valid=abs(v-expected)<1e-6 and abs(ii-current_expected)<1e-8 and abs(ir)<1e-9 and 0<=eta<=1
   if i==.2 and vin==5:valid=valid and .78<=eta<=.821 and abs(eta-.82)<1e-6 and ii<=.286
   x=dict(vin=vin,iout=i,local_ground_offset=offset,vout=v,iin=ii,efficiency=eta,reference_current=ir,passed=bool(valid))
   if a.baseline:
    _,vb,ib,_=run(a.baseline.resolve(),vin,i,offset)[0];x.update(baseline_vout=vb,baseline_iin=-ib,baseline_efficiency=vb*i/(vin*-ib));x['passed']=x['passed'] and abs(vb-v)<1e-6
   results.append(x)
trace=run(model,5,.2,2,True);vpp=max(x[1] for x in trace)-min(x[1] for x in trace);ipp=max(x[2] for x in trace)-min(x[2] for x in trace)
ripple=dict(vin=5,iout=.2,local_ground_offset=2,Vout_pp=vpp,Iin_pp=ipp,passed=bool(abs(vpp-.03)<.0002 and abs(ipp-.015)<.0002))
results.append(ripple);assert len(results)==28
report=dict(engine='external ngspice CLI',source='Datasheets/MORNSUN/F0505XT-1WR3.pdf 2026.08.031-A/9 pp1–3',method='exact MPN nominal efficiency scenario, other voltages/checks engineering model implementation, not measured characteristics across load and temperature',model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),checks=len(results),passed=sum(x['passed'] for x in results),failed=[x for x in results if not x['passed']],results=results)
a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(1 if report['failed'] else 0)
