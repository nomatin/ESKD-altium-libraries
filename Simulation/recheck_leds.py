#!/usr/bin/env python3
"""Actual catalog macro values, published Oasistek source points and fixed-T behavior.
External ngspice. Graph readings are historical digitization, not measurements.
"""
import argparse,pathlib,json,math,subprocess,tempfile,hashlib,re
import openpyxl
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
r=a.root.resolve();par=json.loads((r/'Simulation/LEDs/Parameters.json').read_text());spec={x['id']:x for x in par['components']};res=[]
model=r/'Simulation/LEDs/MY_LIB_LED_DS.ckt'
ng=str(pathlib.Path(a.ngspice).resolve()) if pathlib.Path(a.ngspice).exists() else a.ngspice
def run(deck,expr,temp):
 with tempfile.TemporaryDirectory() as tt:
  t=pathlib.Path(tt);p=t/'x.cir';o=t/'x.dat'
  p.write_text(f'LED catalog verification\n.include "{model}"\n.temp {temp}\n.options gmin=1e-18 abstol=1e-15 reltol=1e-8\n'+deck+f'\n.control\nop\nset wr_singlescale\nset numdgt=16\nwrdata {o} '+expr+'\nquit\n.endc\n.end\n')
  (t/'.spiceinit').write_text('set ngbehavior=ps\n')
  pr=subprocess.run([ng,'-b',str(p)],cwd=t,capture_output=True,text=True,timeout=60)
  if pr.returncode or not o.exists() or 'Using transient op' in pr.stdout+pr.stderr:raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
  return list(map(float,o.read_text().split()))[1:]
def check(book,id,case,v,lo,hi):
 res.append(dict(book=book,id=id,case=case,value=v,min=lo,max=hi,passed=bool(lo<=v<=hi)))
for book in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx'):
 w=openpyxl.load_workbook(r/book,read_only=True,data_only=True)
 rows=[]
 for sheet in w:
  it=sheet.values;h=next(it);rows.extend(dict(zip(h,x)) for x in it if x[0] in spec)
 w.close()
 assert {x['ID'] for x in rows}==set(spec) and len(rows)==len(spec)
 for x in rows:
  id=x['ID'];q=spec[id];name=x['Sim Model Name'];net=x['Sim Netlist'].replace('@DESIGNATOR','Xled').replace('%1','0').replace('%2','an').replace('@MODEL',name)
  net=re.sub(r'@([A-Za-z_][A-Za-z_0-9]*)',lambda m:format(x[m[1]],'.16g'),net)
  for point in q['fit_points']+q['independent_graph_samples']:
   I=point['if_a'];vf=point['vf_v'];tol=max(.001,point.get('reading_tolerance_v',point.get('tolerance_v',0)))
   z=run(net+f'\nI 0 an {I}','v(an)',25)[0]
   check(book,id,f'graph_or_typical_{I}',z,vf-tol,vf+tol)
  z=run(net+'\nI 0 an .02','v(an)',25)[0];t=q['table_at_20ma']
  if t.get('vf_min_v') is not None and t.get('vf_max_v') is not None:check(book,id,'source_table_20mA',z,t['vf_min_v'],t['vf_max_v'])
  for temp in (-55,85):
   y=run(net+'\nI 0 an .02','v(an)',temp)[0];check(book,id,f'fixed_junction_temperature_{temp}',y,z-.001,z+.001)
  ir=q['reverse_datasheet'];z=run(net+f'\nVrev an 0 {-ir["vr_v"]}','i(vrev)',25)[0]
  if ir['ir_max_a'] is not None:check(book,id,'source_reverse_limit',abs(z),0,ir['ir_max_a'])
  else:check(book,id,'reverse_blocking_engineering_window_unit_ambiguous',abs(z),0,1e-6)
report=dict(engine='external ngspice CLI, PSpice compatibility mode',method='actual catalog instance macros; source table/pre-existing graph digitization; fixed junction model temperature, not physical LED thermal model',workbook_sha256={k:hashlib.sha256((r/k).read_bytes()).hexdigest() for k in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx')},model_sha256=hashlib.sha256(model.read_bytes()).hexdigest(),checks=len(res),passed=sum(x['passed'] for x in res),failed=[x for x in res if not x['passed']],results=res)
a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(1 if report['failed'] else 0)
