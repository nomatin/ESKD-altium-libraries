#!/usr/bin/env python3
"""Fresh external ngspice check: current catalog ferrite impedance/DCR, sampled passivity.
Does not assert vendor waveform fit or temperature/DC bias behavior.
"""
import argparse,pathlib,json,math,subprocess,tempfile,hashlib
import openpyxl
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
r=a.root.resolve();w=openpyxl.load_workbook(r/'MY_LIB.xlsx',read_only=True,data_only=True)
s=w['Ферриты'];it=s.values;h=next(it);rows=[dict(zip(h,x)) for x in it if x[0]];w.close()
unique={}
for x in rows:unique.setdefault(x['Sim Model Name'],x)
assert len(rows)==78 and len(unique)==34,(len(rows),len(unique))
out=[]
# Direct datasheet source reviewed: TDK commercial/automotive MPZ2012 p1 characteristics,
# Murata ENFA0005/QNFA9102 and C51E excerpt p.90. Values expressed in ohms.
for m,x in unique.items():
 path=r/x['Sim File'].replace('\\','/');nom=x['ImpedanceOhm'];tol=x['Tolerance'];dcr=x['DCResistanceMaxOhm']
 if tol=='±25%':lo,hi=nom*.75,nom*1.25
 elif tol=='±10 Ом':lo,hi=nom-10,nom+10
 elif '≥20' in tol:lo,hi=20,float('inf')
 elif 'Тип.' in tol:lo,hi=None,None # no guaranteed impedance window
 else:raise ValueError(tol)
 with tempfile.TemporaryDirectory() as td0:
  td=pathlib.Path(td0);cir=td/'x.cir';dc=td/'dc.dat';ac=td/'ac.dat';sweep=td/'sweep.dat'
  cir.write_text(f'ferrite catalog check\n.include "{path}"\n.temp 25\n.options gmin=1e-18 abstol=1e-15 reltol=1e-8\nI1 0 n DC 1m AC 1m\nX1 n 0 {m}\n.control\nop\nset wr_singlescale\nset numdgt=16\nwrdata {dc} v(n)\nalter I1 dc=0\nac lin 1 100Meg 100Meg\nwrdata {ac} v(n)\nac dec 100 1Meg 3Gig\nwrdata {sweep} v(n)\nquit\n.endc\n.end\n')
  pr=subprocess.run([a.ngspice,'-n','-b',str(cir)],capture_output=True,text=True,timeout=60)
  if pr.returncode or 'Error' in pr.stderr or not all(z.exists() for z in [dc,ac,sweep]):raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
  dcval=float(dc.read_text().split()[-1])/.001
  cv=list(map(float,ac.read_text().split()));z=complex(*cv[1:])/.001
  values=[list(map(float,l.split())) for l in sweep.read_text().splitlines() if l.strip()]
  realmin=min(v[1]/.001 for v in values);finite=all(math.isfinite(q) for v in values for q in v)
  dcrpass=0<dcval<=dcr*(1+1e-6);imp=lo is None or lo<=abs(z)<=hi;passive=finite and realmin>=0
 out.append(dict(id=x['ID'],mpn=x['MPN'],model=m,source=x['Datasheet'].split('\\')[-1],rated_impedance=nom,tolerance=tol,dc_limit=dcr,dc_ohm=dcval,impedance_abs_100MHz_ohm=abs(z),impedance_real_100MHz_ohm=z.real,impedance_imag_100MHz_ohm=z.imag,impedance_window=[lo,hi if hi is None or math.isfinite(hi) else None],impedance_pass=imp if lo is not None else None,min_real_1MHz_to_3GHz_ohm=realmin,sampled_points=len(values),dc_pass=dcrpass,sampled_positive_real=passive,model_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
report=dict(engine='external ngspice CLI',method='actual model files at 25C, zero DC bias for AC, 1mA small signal; DCR at 1mA; compare source-confirmed catalog limits; sampled real impedance not full mathematical passivity proof',workbook_sha256=hashlib.sha256((r/'MY_LIB.xlsx').read_bytes()).hexdigest(),catalog_rows=len(rows),unique_models=len(unique),checks=sum(2+(x['impedance_pass'] is not None) for x in out),passed=sum(int(x['dc_pass'])+int(x['sampled_positive_real'])+int(x['impedance_pass'] is True) for x in out),failed=[x for x in out if not x['dc_pass'] or not x['sampled_positive_real'] or x['impedance_pass'] is False],results=out)
a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items() if k!='results'})
raise SystemExit(1 if report['failed'] else 0)
