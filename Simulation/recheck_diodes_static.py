#!/usr/bin/env python3
"""Source-table static checks, all 54 PN/Schottky models and 59 individual junctions.
Sources: Vishay 1N4148W/WS p2; Nexperia/NXP BAS16 p6, BAV70/BAV99, BAT54 family;
Diotec S1/ES1 p2; Yangjie SS12/22/32 p1 merged-column tables. No MixedSim.
"""
import argparse,pathlib,json,math,subprocess,tempfile,hashlib,re
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--models',type=pathlib.Path,help='when supplied, use candidate model files from this directory if present');p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
r=a.root.resolve();spec=[]
for i in range(1,55):
 id=f'VD{i:04}';paths=list((r/'Simulation/Diodes').glob(f'MY_LIB_{id}_*.ckt'));assert len(paths)==1
 m=paths[0];m=(a.models/m.name).resolve() if a.models and (a.models/m.name).is_file() else m
 lines=m.read_text().splitlines();header=next(l for l in lines if l.upper().startswith('.SUBCKT')).split();name=header[1];pins=header[2:]
 js=[l.split()[1:3] for l in lines if l.startswith('D') and l.split()[0].startswith(('Dcore','D1','D2'))]
 assert len(js) in (1,2),(m,js)
 if i in (1,2):vf=[(.01,1),(.1,1.2)];ir=[(20,25e-9),(75,1e-6),(100,100e-6)];cap=(0,1.5e-12)
 elif i in (3,4,5):vf=[(.001,.715),(.01,.855),(.05,1),(.15,1.25)];ir=[(25,30e-9),(80,.5e-6)];cap=(0,1.5e-12)
 elif 6<=i<=16:
  vr=[50,100,200,400,600,800,1000,1300,1600,1800,2000][i-6]
  vf=[(1,1.1)];ir=[(vr,1e-6 if i<=12 else 5e-6)];cap=None
 elif 17<=i<=23:
  vr=[50,100,150,200,300,400,600][i-17];vf=[(1,.92 if i<=20 else 1.3 if i<=22 else 1.7)];ir=[(vr,5e-6)];cap=None
 elif 24<=i<=27:
  vf=[(.0001,.24),(.001,.32),(.01,.4),(.03,.5),(.1,.8)];ir=[(25,2e-6)];cap=(1,10e-12)
 else:
  j=(i-28)%9;current=(i-28)//9+1;vr=[20,30,40,50,60,80,100,150,200][j];vf=[(current,[.5,.5,.5,.7,.7,.85,.85,.9,.9][j])];ir=[(vr,.5e-3 if j<5 else .1e-3)];cap=None
 for idx,(an,ka) in enumerate(js):
  nodes={an:'an',ka:'ka'}
  for aa,kk in js:
   if [aa,kk]!=[an,ka]:
    if aa in nodes:nodes[kk]=nodes[aa]
    elif kk in nodes:nodes[aa]=nodes[kk]
  assert set(nodes)==set(pins),(m,nodes,pins)
  spec.append(dict(id=id,junction=idx+1,source_file=m,name=name,node_map=nodes,pins=pins,vf=vf,ir=ir,cap=cap))
assert len(spec)==59
with tempfile.TemporaryDirectory() as td0:
 td=pathlib.Path(td0);cir=td/'x.cir';data=td/'x.dat'
 includes='\n'.join(f'.include "{m}"' for m in sorted(set(x['source_file'] for x in spec)))
 out=[]
 def run(cases,mode):
  deck=[];expr=[]
  for j,(x,kind,stim,limit) in enumerate(cases):
   an='an'+str(j);ka='0';nodes=[an if x['node_map'][z]=='an' else ka for z in x['pins']]
   deck.append('X'+str(j)+' '+' '.join(nodes)+' '+x['name'])
   if kind=='VF':deck.append(f'I{j} 0 {an} {stim}');expr.append(f'v({an})')
   elif kind=='IR':deck.append(f'V{j} {an} 0 {-stim}');expr.append(f'i(v{j})')
   else:deck.append(f'V{j} {an} 0 DC {-stim} AC 1m');expr.append(f'i(v{j})')
  data.unlink(missing_ok=True)
  cir.write_text('diode source checks\n'+includes+'\n.temp 25\n.options gmin=1e-18 abstol=1e-15 reltol=1e-8\n'+ '\n'.join(deck)+f'\n.control\n{mode}\nset wr_singlescale\nset numdgt=16\nwrdata {data} '+' '.join(expr)+'\nquit\n.endc\n.end\n')
  pr=subprocess.run([a.ngspice,'-n','-b',str(cir)],capture_output=True,text=True,timeout=60)
  if pr.returncode or not data.exists() or 'Using transient op' in pr.stdout+pr.stderr:raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
  vals=list(map(float,data.read_text().split()))[1:]
  if mode!='op': vals=[complex(a,b) for a,b in zip(vals[::2],vals[1::2])]
  assert len(vals)==len(cases)
  for (x,k,stim,limit),v in zip(cases,vals):
   if k=='Cd':v=-v.imag/(2*math.pi*1e6*.001)
   if k=='IR':v=abs(v)
   tol=.001 if k=='VF' else 1e-12 if k=='IR' else 1e-15
   out.append(dict(id=x['id'],junction=x['junction'],case=k,stimulus=stim,actual=v,max=limit,passed=bool(0<=v<=limit+tol),model_sha256=hashlib.sha256(x['source_file'].read_bytes()).hexdigest()))
 dc=[(x,k,stim,maxim) for x in spec for k,points in [('VF',x['vf']),('IR',x['ir'])] for stim,maxim in points]
 ac=[(x,'Cd',*x['cap']) for x in spec if x['cap'] is not None]
 run(dc,'op');run(ac,'ac lin 1 1Meg 1Meg')
report=dict(engine='external ngspice CLI',method='direct tabulated source maxima at 25C, VF pulses as isothermal DC approximation, leakage in stated conditions, Cd at 1MHz where specified; no arbitrary extrapolated temperature or missing capacitance assumptions',models=54,junctions=len(spec),checks=len(out),passed=sum(x['passed'] for x in out),failed=[x for x in out if not x['passed']],results=out)
a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(1 if report['failed'] else 0)
