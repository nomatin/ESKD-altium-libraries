#!/usr/bin/env python3
"""ADuM3160 functional bidirectional/full-speed pin impedance regression.
Analog Devices Rev D p3 Table 1, p9 pin descriptions, p10 truth table, p12 PCB layout.
External ngspice PSpice mode. Not USB timing, supply-current, isolation-voltage or compliance QA.
"""
import argparse,json,pathlib,subprocess,tempfile,bisect,hashlib,math
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--model',type=pathlib.Path);p.add_argument('--baseline',type=pathlib.Path);p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
r=a.root.resolve();model=(a.model or r/'Simulation/Isolators/ADUM3160BRWZ.ckt').resolve()
ng=str(pathlib.Path(a.ngspice).resolve()) if pathlib.Path(a.ngspice).exists() else a.ngspice
results=[]
def run(model,body,expr,cmd):
 with tempfile.TemporaryDirectory(prefix='adumqa_') as tt:
  t=pathlib.Path(tt);f=t/'x.cir';o=t/'data';(t/'.spiceinit').write_text('set ngbehavior=ps\n')
  f.write_text(f'ADUM3160 functional verification\n.include "{model}"\n.temp 25\n'+body+f'\n.control\n{cmd}\nset wr_singlescale\nset numdgt=16\nwrdata {o} '+expr+'\nquit\n.endc\n.end\n')
  pr=subprocess.run([ng,'-b',str(f)],cwd=t,capture_output=True,text=True,timeout=60)
  if pr.returncode or not o.exists() or 'timestep too small' in (pr.stdout+pr.stderr).lower():raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
  return [list(map(float,x.split())) for x in o.read_text().splitlines()]
def interp(trace,t):
 times=[v[0] for v in trace];i=bisect.bisect_left(times,t)
 if i==0:return trace[0][1:]
 if i==len(trace):return trace[-1][1:]
 a,b=trace[i-1],trace[i];return [x+(y-x)*(t-a[0])/(b[0]-a[0]) for x,y in zip(a[1:],b[1:])]
def setup(power,offset,fs,pden,pin):
 vs=f'Vret ret 0 {offset}\nV1 bus1 0 {power}\nV2 bus2 ret {power}\n'
 if power<4:
  g1='bus1';g2='bus2'
 else:
  g1='vdd1';g2='vdd2'
  vs+='C1 vdd1 0 .1u\nC2 vdd2 ret .1u\n'
 upctl=g1 if fs else '0';dnctl=g2 if fs else 'ret';pd=g1 if pden else '0';pin=g2 if pin else 'ret'
 return vs,f'X1 bus1 0 {g1} {pd} {upctl} um up 0 ret ddp ddm {pin} {dnctl} {g2} ret bus2 ADUM3160BRWZ'
def stimulus(power,offset,fs,direction,load=15000,ext=0,enable=True,pden=False,weak=False):
 body,inst=setup(power,offset,fs,pden,enable)
 src_ref='0' if direction=='UtoD' else 'ret'
 dst_ref='ret' if direction=='UtoD' else '0'
 src=('up','um') if direction=='UtoD' else ('ddp','ddm')
 dst=('ddp','ddm') if direction=='UtoD' else ('up','um')
 # J/K/J/K states, source uses ideal pin drive; external series resistors on both sides when selected.
 bit=83.333e-9 if fs else 666.667e-9;t0=100e-9
 a1,b1=(3.3,0) if fs else (0,3.3)
 for i,(node,x,y) in enumerate(zip(src,(a1,b1),(b1,a1))):
  drv='src'+str(i)
  pts=[(0,x),(t0,x),(t0+1e-9,y),(t0+bit,y),(t0+bit+1e-9,x),(t0+2*bit,x),(t0+2*bit+1e-9,y),(t0+3*bit,y)]
  body+=f'Vsrc{i} {drv} {src_ref} PWL('+' '.join(f'{t:.12g} {v}' for t,v in pts)+')\n'
  body+=f'Rsrc{i} {drv} {node} {ext if ext else .001}\n'
 body+=inst+'\n'
 if weak:body+=f'Vbias bias {dst_ref} 1.2\n'
 high_idx=1 if fs else 0
 for i,node in enumerate(dst):
  d='dest'+str(i);body+=f'Rseries{i} {node} {d} {ext if ext else .001}\nCload{i} {d} {dst_ref} {50 if fs else 450}p\n'
  if weak:body+=f'Rload{i} {d} bias 100k\n'
  else:body+=f'Rload{i} {d} {dst_ref} {load if i==high_idx else 15000}\n'
 expr='v(dest0) v(dest1) i(vret)' if dst_ref=='0' else 'v(dest0,ret) v(dest1,ret) i(vret)'
 cmd=f'tran {0.2 if fs else 1}n {t0+3*bit:.12g}'
 return body,expr,cmd,[t0+.5*bit,t0+1.5*bit,t0+2.5*bit],high_idx
def rec(name,passed,**kw):results.append(dict(case=name,passed=bool(passed),**kw))
for direction in ('UtoD','DtoU'):
 for offset in (-2,0,5):
  for power in (3.3,5):
   for fs in (True,False):
    # Electrical physical pin impedance at steady K from two resistive loads, no external termination.
    vals=[]
    for load in (1e9,1000):
     b,e,c,t,hi=stimulus(power,offset,fs,direction,load,0,True,False)
     v=interp(run(model,b,e,c),t[0]);vals.append(v[hi])
    z=1000*(vals[0]-vals[1])/vals[1]-.001
    rec('pin_output_impedance',4<=z<=20 if fs else 44.9<=z<=45.1,direction=direction,offset=offset,power=power,FS=fs,resistance_ohm=z,basis='FS source limit; LS prior approximation unchanged')
    # Functional packet states with specified external resistor for FS, LS none.
    b,e,c,t,hi=stimulus(power,offset,fs,direction,15000,24 if fs else 0,True,True)
    trace=run(model,b,e,c)
    for k,tm in enumerate(t):
     v=interp(trace,tm);lowhigh=(hi if k%2==0 else 1-hi)
     rec('K/J/K_state',v[lowhigh]>=2.8 and v[1-lowhigh]<=.3 and abs(v[2])<1e-8,direction=direction,offset=offset,power=power,FS=fs,state='K' if k%2==0 else 'J',V=v[:2],reference_current_A=v[2])
    if a.baseline and fs:
     b,e,c,t,hi=stimulus(power,offset,fs,direction,1000,0,True,False)
     old=interp(run(a.baseline.resolve(),b,e,c),t[0])[hi]
     results[-4]['baseline_loaded_V']=old
  # PIN low, PDEN low, weak receiving load; output and pull-ups should be disconnected.
  b,e,c,t,hi=stimulus(3.3,offset,True,direction,enable=False,pden=False,weak=True)
  v=interp(run(model,b,e,c),t[0])
  rec('PIN_low_high_Z',all(abs(k-1.2)<.01 for k in v[:2]) and abs(v[2])<1e-8,direction=direction,offset=offset,V=v[:2],reference_current_A=v[2])
# Source p9: PDEN is read when exiting reset. Test only fixed straps, not dynamic toggling;
# original model approximates it as live; explicit documented limitation.
for pden in (False,True):
 for offset in (-2,0,5):
  b,inst=setup(3.3,offset,True,pden,False)
  b+=inst+'\nVdp ddp ret 1\nVdm ddm ret 1\n'
  val=run(model,b,'i(vdp) i(vdm) i(vret)','op')[0][1:]
  expected=1/15000 if pden else 0
  rec('PDEN_reset_strap_nominal',all(abs(abs(v)-expected)<1e-6 for v in val[:2]) and abs(val[2])<1e-8,PDEN=pden,offset=offset,current_A=val[:2],reference_current_A=val[2],basis='static reset strap, nominal 15k pull-down approximation')
assert len(results)==108,len(results)
report=dict(engine='external ngspice CLI/PSpice compatibility',source='https://www.analog.com/media/en/technical-documentation/data-sheets/ADuM3160.pdf Rev D pp3,9,10,12; local Rev C agrees',model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),checks=len(results),passed=sum(x['passed'] for x in results),failed=[x for x in results if not x['passed']],results=results,limitations='Not native MixedSim; simplified direction logic, PDEN live instead of reset latch, no calibrated delay/rise/jitter/power, no USB compliance.')
a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(1 if report['failed'] else 0)
