#!/usr/bin/env python3
"""ES1A…J recovery, Diotec IF=.5A -> IR=1A, measurement threshold .25A.
RL not specified by vendor. Chosen 25 ohm; 10/40 ohm sensitivity; 100 ohm historical contrast.
Fresh external ngspice. Source current transitions and actual peak reverse voltage explicitly checked.
"""
import argparse,pathlib,subprocess,tempfile,json,re,math,hashlib
a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);a.add_argument('--models',type=pathlib.Path,help='directory containing candidate .ckt files, defaults to current root Simulation/Diodes');a.add_argument('--ngspice',default='ngspice');a.add_argument('--output',type=pathlib.Path,required=True);a.add_argument('--step-ps',type=float,default=5);o=a.parse_args()
R=o.root.resolve();NG=o.ngspice;models=(o.models or R/'Simulation/Diodes').resolve();out=[]
for k in range(17,24):
 id=f'VD{k:04}';p=models/f'MY_LIB_{id}_D.ckt';j=json.loads((R/f'Simulation/Diodes/Tests/extended_es_recovery_{id}.json').read_text())
 vforward=float(re.search(r'PWL\(0 ([\d.]+)',j['spice'])[1])-50
 limit=[15,15,15,15,25,25,35][k-17];rating=[50,100,150,200,300,400,600][k-17]
 for resistance in (10,25,40,100):
  with tempfile.TemporaryDirectory() as tt:
   t=pathlib.Path(tt);f=t/'bench.cir';data=t/'data'
   v0=.5*resistance+vforward;v1=-resistance+vforward;step=o.step_ps
   f.write_text(f'ES1 trr\n.include "{p}"\n.temp 25\n.options reltol=1e-8 abstol=1e-14 method=gear\nVd drv 0 PWL(0 {v0} 100n {v0} 100.01n {v1} 300n {v1})\nR drv a {resistance}\nVs a n 0\nX n 0 MY_LIB_{id}_D\n.control\ntran {step}p 300n 99n {step}p\nset wr_singlescale\nset numdgt=16\nwrdata {data} i(vs) v(n)\nquit\n.endc\n.end\n')
   pr=subprocess.run([NG,'-n','-b',str(f)],capture_output=True,text=True,timeout=60)
   if pr.returncode or not data.exists() or 'timestep too small' in (pr.stdout+pr.stderr).lower():raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
   vs=[list(map(float,x.split())) for x in data.read_text().splitlines()]
   def cross(level,fall):
    for (t1,i1,_),(t2,i2,_) in zip(vs,vs[1:]):
     if (i1>=level>i2 if fall else i1<=level<i2):
      return t1+(t2-t1)*(level-i1)/(i2-i1)
    raise RuntimeError(f'no crossing {id} {resistance}')
   t0=cross(0,True);t1=cross(-.25,False);rr=(t1-t0)*1e9
   IF=vs[0][1];IR=-min(x[1] for x in vs);VR=-min(x[2] for x in vs)
   valid=abs(IF-.5)<=.001 and abs(IR-1)<=.001 and VR<=rating
   tail=[x[1] for x in vs if 250e-9<=x[0]<=299e-9];rip=max(tail)-min(tail)
   out.append(dict(id=id,RL_ohm=resistance,IF_A=IF,IRpeak_A=IR,reverse_peak_V=VR,rated_V=rating,trr_ns=rr,limit_ns=limit,
                   fixture_valid=valid,trr_pass=rr<limit,tail_A=tail[-1],tail_ripple_A=rip,tail_pass=(-.001<=tail[-1]<=1e-6 and 0<=rip<=2e-6),
                   historical_time_window_pass=.98*limit<=rr<=1.02*limit,model_sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
required=[x for x in out if x['RL_ohm'] in (10,25,40)]
historical=[x for x in out if x['RL_ohm']==100 and x['id']!='VD0017']
excluded=[x for x in out if x['RL_ohm']==100 and x['id']=='VD0017']
assert len(required)==21 and len(historical)==6 and len(excluded)==1
failed=[x for x in required if not (x['fixture_valid'] and x['trr_pass'] and x['tail_pass'])]+[x for x in historical if not (x['fixture_valid'] and x['historical_time_window_pass'] and x['tail_pass'])]
report=dict(checks=len(required)+len(historical),required_cases=len(required),historical_applicable_cases=len(historical),passed=len(required)+len(historical)-len(failed),failed=failed,excluded_historical={'id':'VD0017','RL_ohm':100,'reason':'reverse peak exceeds 50V rating; not a valid test'},engine='external ngspice CLI',source='Datasheets/Diodes/ES1A_ES1J_Diotec.pdf, p2 Characteristics, footnote 1 IF=.5A through IR=1A to IR=.25A; RL unspecified',step_ps=o.step_ps,reltol=1e-8,abstol=1e-14,results=out)
o.output.write_text(json.dumps(report,indent=2))
for x in out:print(x['id'],x['RL_ohm'],f'trr={x["trr_ns"]:.6f}ns VR={x["reverse_peak_V"]:.6f}V',x['fixture_valid'],x['trr_pass'],x['tail_pass'])

raise SystemExit(1 if failed else 0)
