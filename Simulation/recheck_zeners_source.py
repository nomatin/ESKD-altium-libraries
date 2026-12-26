#!/usr/bin/env python3
"""Check all Nexperia zeners against source tables directly parsed using pdftotext and fresh external ngspice. No MixedSim."""
import pathlib,subprocess,re,json,openpyxl,math,tempfile,hashlib
import argparse
a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);a.add_argument('--ngspice',default='ngspice');a.add_argument('--pdf-to-text',default='pdftotext');a.add_argument('--output',type=pathlib.Path,required=True);args=a.parse_args()
R=args.root.resolve();NG=args.ngspice
sources={'BZT52-B':'BZT52_B_Nexperia.pdf','BZT52-C':'BZT52_C_Nexperia.pdf','BZX84':'BZX84_Nexperia.pdf'}
table={}
def floatify(v):return float(v.replace('−','-'))
for family,file in sources.items():
 p=R/'Datasheets/Diodes'/file
 text=subprocess.check_output([args.pdf_to_text,'-layout',str(p),'-'],text=True); cur=None
 for line in text.splitlines():
  s=line.split()
  if not s:continue
  if len(s)==12 and re.fullmatch(r'\d+V\d|\d+',s[0]) and s[1] in 'ABC':
   code,sel=s[:2]; vals=s[2:]
  elif family=='BZT52-B' and len(s)==11 and re.fullmatch(r'\d+V\d|\d+',s[0]):
   code,sel=s[0],'B';vals=s[1:]
  elif family=='BZX84' and len(s)==3 and s[0] in ('A','B','C') and cur:
   code,vals0=cur;sel=s[0];vals=s[1:]+vals0[2:]
  else:continue
  try:vals=[floatify(v) for v in vals]
  except ValueError:continue
  if len(vals)!=10 or not 1<=vals[0]<=80:continue
  if len(s)==12:cur=(code,[str(v) for v in vals])
  mpn=family.split('-')[0]+'-'+sel+code
  table[mpn]=dict(zip(['min','max','rdlow','rdhigh','IRuA','VR','SZmin','SZmax','Cdpf','surge'],vals),source=file)
w=openpyxl.load_workbook(R/'MY_LIB.xlsx',read_only=True,data_only=True)
s=w['Диоды'];it=s.values;h=next(it);rows=[dict(zip(h,v)) for v in it if v[0] and v[0]>='VD0055']
def clean(mpn):
 return mpn.split(',')[0].strip()
specs={}
for row in rows:
 id=row['ID'];mpn=clean(row['MPN']);x=table[mpn];f=float(re.search(r'([\d.]+)',mpn.split('-')[-1].replace('V','.'))[1])
 # voltage code 2V4 etc; independent current rule by source tables
 bzt=mpn.startswith('BZT52')
 vzI=.005 if f<=24 else .002
 lowI, highI=(.001,.005) if (f<=24 or bzt and f<=51) else (.0005,.002)
 szI=.005 if bzt or f<=24 else .002
 specs[id]=dict(x,mpn=mpn,VzCurrent=vzI,RdifLowCurrent=lowI,RdifHighCurrent=highI,SzCurrent=szI,model=row['Sim Model Name'],file=row['Sim File'].replace('\\','/'))
assert len(specs)==181,len(specs)
with tempfile.TemporaryDirectory() as td0:
 td=pathlib.Path(td0)
 inc='\n'.join(f'.include "{R/x["file"]}"' for x in specs.values())
 def simulate(body,expr,temp=25,ac=False,tag=''):
  p=td/'test.cir';o=td/'test.dat';o.unlink(missing_ok=True)
  p.write_text(f'zener datasheet direct verification {tag}\n{inc}\n.temp {temp}\n.options gmin=1e-18 abstol=1e-15 reltol=1e-8\n'+body+'\n.control\n'+('ac lin 1 1Meg 1Meg' if ac else 'op')+f'\nset wr_singlescale\nset numdgt=16\nwrdata {o} '+expr+'\nquit\n.endc\n.end\n')
  pr=subprocess.run([NG,'-n','-b',str(p)],capture_output=True,text=True,timeout=60)
  if pr.returncode or not o.exists() or 'Using transient op' in pr.stdout+pr.stderr:raise RuntimeError(pr.stdout[-2000:]+pr.stderr[-2000:])
  vals=list(map(float,o.read_text().split()))[1:]
  return [complex(a,b) for a,b in zip(vals[::2],vals[1::2])] if ac else vals
 body=[];expr=[]
 for id,x in specs.items():
  m=x['model']
  for key,I in [('vz',x['VzCurrent']),('sz',x['SzCurrent']),('rlo1',x['RdifLowCurrent']*.999),('rlo2',x['RdifLowCurrent']*1.001),('rhi1',x['RdifHighCurrent']*.999),('rhi2',x['RdifHighCurrent']*1.001)]:
   n=id+key;body.extend([f'I{n} 0 n{n} {I}',f'X{n} 0 n{n} {m}']);expr.append(f'v(n{n})')
  n=id+'leak';body.extend([f'V{n} n{n} 0 {x["VR"]}',f'X{n} 0 n{n} {m}']);expr.append(f'i(v{n})')
  n=id+'vf';body.extend([f'I{n} 0 n{n} .01',f'X{n} n{n} 0 {m}']);expr.append(f'v(n{n})')
 vals=simulate('\n'.join(body),' '.join(expr))
 assert len(vals)==len(expr)
 d=dict(zip(expr,vals))
 body=[];expr=[]
 for id,x in specs.items():
  n=id+'sz';body.extend([f'I{n} 0 n{n} {x["SzCurrent"]}',f'X{n} 0 n{n} {x["model"]}']);expr.append(f'v(n{n})')
 t26=dict(zip(expr,simulate('\n'.join(body),' '.join(expr),26)))
 body=[];expr=[]
 for id,x in specs.items():
  n=id+'cap';body.extend([f'V{n} n{n} 0 DC 0 AC 1m',f'X{n} 0 n{n} {x["model"]}']);expr.append(f'i(v{n})')
 ac=dict(zip(expr,simulate('\n'.join(body),' '.join(expr),ac=True)))
out=[]
for id,x in specs.items():
 v=lambda key:d[f'v(n{id}{key})']
 rlo=(v('rlo2')-v('rlo1'))/(.002*x['RdifLowCurrent'])
 rhi=(v('rhi2')-v('rhi1'))/(.002*x['RdifHighCurrent'])
 sz=1000*(t26[f'v(n{id}sz)']-v('sz'))
 leak=-d[f'i(v{id}leak)']*1e6
 cap=-ac[f'i(v{id}cap)'].imag/(2*math.pi*1e6*.001)*1e12
 meas=dict(VZ=v('vz'),RdifLow=rlo,RdifHigh=rhi,SZ=sz,IRuA=leak,VF=v('vf'),Cdpf=cap)
 checks=dict(VZ=x['min']-.001<=meas['VZ']<=x['max']+.001,RdifLow=0<=rlo<=x['rdlow']*1.001,RdifHigh=0<=rhi<=x['rdhigh']*1.001,SZ=x['SZmin']-.001<=sz<=x['SZmax']+.001,IR=0<=leak<=x['IRuA']+.000001,VF=meas['VF']<=.901,Cd=0<=cap<=x['Cdpf']*1.001)
 out.append(dict(id=id,**x,meas=meas,checks=checks))
report=dict(engine='external ngspice CLI',workbook_sha256=hashlib.sha256((R/'MY_LIB.xlsx').read_bytes()).hexdigest(),source_sha256={f:hashlib.sha256((R/'Datasheets/Diodes'/f).read_bytes()).hexdigest() for f in sources.values()},checks=sum(len(x['checks']) for x in out),passed=sum(sum(x['checks'].values()) for x in out),failed=[dict(id=x['id'],check=k) for x in out for k,v in x['checks'].items() if not v],model_sha256={x['file']:hashlib.sha256((R/x['file']).read_bytes()).hexdigest() for x in out},results=out)
args.output.parent.mkdir(exist_ok=True,parents=True);args.output.write_text(json.dumps(report,indent=2))
from collections import Counter
fails=[(x['id'],x['mpn'],k,x['meas']) for x in out for k,v in x['checks'].items() if not v]
print(len(out),'rows',sum(len(x['checks']) for x in out),'checks',len(fails),'failed',Counter(k for _,_,k,_ in fails))
for x in fails[:35]:print(x)
raise SystemExit(1 if fails else 0)
