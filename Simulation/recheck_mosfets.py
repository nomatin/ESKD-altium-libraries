#!/usr/bin/env python3
"""Replay archived MOSFET stimuli/criteria with actual current Excel parameters in ngspice CLI.
Additionally verify the third BSS138N source Rds(on) anchor, and source IDSS limits.
Historical results untouched. Optional --candidate applies proposed rounded VT0002 parameters.
"""
import argparse,json,math,hashlib,pathlib,re,subprocess,tempfile,bisect
import openpyxl
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--candidate',action='store_true');a=p.parse_args()
r=a.root.resolve()
src_limits={'VT0001':(60,.1e-6),'VT0002':(60,.1e-6),'VT0003':(-60,1e-6),'VT0004':(-20,1e-6),'VT0005':(16,1e-6),'VT0006':(24,1e-6),'VT0007':(24,1e-6),'VT0008':(-30,1e-6),'VT0009':(60,20e-6)}
out=[]
def execute(model,deck,expr,cmd):
 with tempfile.TemporaryDirectory() as td0:
  td=pathlib.Path(td0);cir=td/'x.cir';data=td/'x.dat'
  cir.write_text(f'mosfet regression\n.include "{model}"\n.temp 25\n'+deck+'\n.control\n'+cmd+f'\nset wr_singlescale\nset numdgt=16\nwrdata {data} '+expr+'\nquit\n.endc\n.end\n')
  pr=subprocess.run([a.ngspice,'-n','-b',str(cir)],capture_output=True,text=True,timeout=30)
  logs=pr.stdout+pr.stderr
  if not data.exists() or pr.returncode or 'Using transient op' in logs or re.search(r'^\s*(error|fatal error)',logs,re.I|re.M):raise RuntimeError(logs[-3000:])
  return [list(map(float,x.split())) for x in data.read_text().splitlines() if x.strip()]
def record(id,book,test,case,val,limits,kind='historical criterion'):
 # tiny absolute epsilon only for numerical zero / exact equality; keep acceptance window.
 tol=max(abs(limits[0]),abs(limits[1]))*1e-9+1e-14
 out.append(dict(id=id,book=book,test=test,case=case,value=val,min=limits[0],max=limits[1],passed=limits[0]-tol<=val<=limits[1]+tol,basis=kind))
for book in ['MY_LIB.xlsx','MY_LIB_IEC.xlsx']:
 w=openpyxl.load_workbook(r/book,read_only=True,data_only=True)
 seen=set()
 for s in w:
  it=s.values;h=next(it)
  for values in it:
   if not values[0] or not str(values[0]).startswith('VT'):continue
   row=dict(zip(h,values));id=row['ID'];assert id not in seen;seen.add(id);f=r/row['Sim File'].replace('\\','/')
   if a.candidate and id=='VT0002':row.update(VT_KP=.301775,VT_THETA=.879231)
   net=row['Sim Netlist'].replace('@DESIGNATOR','XCUT').replace('%1','g').replace('%2','0').replace('%3','d').replace('@MODEL',row['Sim Model Name'])
   net=re.sub(r'@([A-Za-z_][A-Za-z_0-9]*)',lambda m:format(row[m[1]],'.16g'),net)
   for t in ['T1','T2','T3','T4','T5','T6a','T6b','T6c']:
    j=json.loads((r/f'Simulation/Transistors/Tests/mosfet_{id}_{t}.json').read_text())
    lines=j['spice'].splitlines();cmd=next(x.lstrip('.')[0:] for x in lines if x.upper().startswith(('.OP','.AC ','.TRAN ')))
    deck='\n'.join(net if l.startswith('XCUT ') else l for l in lines if not l.startswith('.') and not l.startswith('*'))
    if j.get('checks'):
     for c in j['checks']:
      x=execute(f,deck,c['signal'],cmd)[0][-1];record(id,book,t,c['signal'],x,[c['min'],c['max']])
    else:
     for c in j['measurements']:
      if c['type']=='capacitance_series':
       row0=execute(f,deck,c['voltage']+' '+c['current'],cmd)[0];vol=complex(*row0[1:3]);cur=complex(*row0[3:5])*c['current_sign'];z=vol/cur;x=-1/(2*math.pi*c['frequency_hz']*z.imag)
      else:
       trace=execute(f,deck,c['signal'],cmd);ts=[z[0] for z in trace];i=bisect.bisect_left(ts,c['x']);t0,v0=trace[i-1];t1,v1=trace[i];x=v0+(v1-v0)*(c['x']-t0)/(t1-t0)
      record(id,book,t,c['id'],x,[c['limits']['min'],c['limits']['max']])
   v,maxi=src_limits[id]
   x=execute(f,f'Vg g 0 0\nVd d 0 {v}\n'+net,'i(vd)','op')[0][-1]
   record(id,book,'source IDSS','abs leakage_A',abs(x),[0,maxi],'direct source datasheet at 25 C VGS=0')
   if id=='VT0002':
    x=execute(f,'Vg g 0 4.5\nId 0 d .03\n'+net,'v(d)','op')[0][-1]/.03
    record(id,book,'source extra Rds','Rds_ohm',x,[0,4],'Infineon BSS138N Rev2.86 p2: 4.5 V, 30 mA, Rds(on) max 4 ohm')
 w.close()
 assert seen=={f'VT{i:04}' for i in range(1,10)},seen
report=dict(engine='ngspice 44.2 CLI',candidate_rounded=a.candidate,workbook_sha256={k:hashlib.sha256((r/k).read_bytes()).hexdigest() for k in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx')},method='Archived stimulus and criteria, current macro values; independent extra source conditions; no MixedSim',checks=len(out),passed=sum(x['passed'] for x in out),failed=[x for x in out if not x['passed']],results=out)
a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(0 if not report['failed'] else 1)
