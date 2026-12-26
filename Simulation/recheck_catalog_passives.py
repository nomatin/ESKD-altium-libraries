#!/usr/bin/env python3
"""Independent ngspice check of actual cached catalog passive parameters; no Altium.
Requires openpyxl, ngspice on PATH (or --ngspice). Never edits workbooks/historical tests.
"""
import argparse, cmath, hashlib, json, math, pathlib, re, subprocess, tempfile
import openpyxl

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def rows(path):
    w=openpyxl.load_workbook(path,read_only=True,data_only=True)
    by={}
    for sheet in w:
        r=sheet.iter_rows(values_only=True)
        h=next(r)
        for x in r:
            if x[0] and x[0] in by: raise ValueError(f'duplicate ID {x[0]}')
            if x[0]: by[x[0]]=dict(zip(h,x))
    w.close()
    return by

def spice_num(s):
    if isinstance(s,(float,int)):return float(s)
    m=re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)([a-zA-Z]*)',str(s))
    if not m:raise ValueError(s)
    return float(m[1])*{'':1,'r':1,'t':1e12,'g':1e9,'meg':1e6,'k':1e3,'m':1e-3,'u':1e-6,'n':1e-9,'p':1e-12,'f':1e-15}[m[2].lower()]

def model(root,row):
    path=root/row['Sim File'].replace('\\','/')
    if not path.is_file():raise ValueError(path)
    return path

def instance(row,nodes):
    src=row['Sim Netlist'].replace('@DESIGNATOR','X'+row['ID']).replace('@MODEL',row['Sim Model Name'])
    src=re.sub(r'%([1-9][0-9]*)',lambda m:nodes[int(m[1])-1],src)
    fields={k.upper():v for k,v in row.items()}
    src=re.sub(r'@([A-Za-z0-9_]+)',lambda m:format(spice_num(fields[m[1].upper()]),'.16g'),src)
    return src

def run(root,ng,rs,deck,expr,freq,temp,wd,tag):
    files=sorted({model(root,r) for r in rs})
    out=wd/(tag+'.txt');cir=wd/(tag+'.cir');log=wd/(tag+'.log')
    inc='\n'.join(f'.include "{p}"' for p in files)
    a='op' if freq is None else f'ac lin 1 {freq} {freq}'
    # wrdata outputs one scale column, then each data vector as one real or two complex columns.
    cir.write_text(f'catalog passive check\n{inc}\n.temp {temp}\n.options gmin=1e-18 abstol=1e-15 reltol=1e-8\n'+
                   '\n'.join(deck)+f'\n.control\nset wr_singlescale\nset numdgt=16\n{a}\nwrdata {out} '+' '.join(expr)+'\nquit\n.endc\n.end\n')
    p=subprocess.run([ng,'-b','-o',str(log),str(cir)],capture_output=True,text=True,timeout=120)
    if p.returncode or not out.is_file() or re.search(r'^\s*(error|fatal error)',log.read_text(),re.I|re.M):
        raise RuntimeError(f'{tag}: '+log.read_text()[-3000:])
    vals=list(map(float,out.read_text().split()))[1:]
    if freq is None:
        assert len(vals)==len(expr),(tag,len(vals),len(expr))
        return vals
    assert len(vals)==2*len(expr),(tag,len(vals),len(expr))
    return [complex(a,b) for a,b in zip(vals[::2],vals[1::2])]

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1])
    a.add_argument('--ngspice',default='ngspice')
    a.add_argument('--output',type=pathlib.Path,required=True)
    o=a.parse_args();root=o.root.resolve()
    books=[root/x for x in ['MY_LIB.xlsx','MY_LIB_IEC.xlsx']]
    cats=[rows(x) for x in books]
    res=[]; meta=[]
    def check(book,id,case,actual,expected,rtol=1e-5,atol=1e-10):
        delta=abs(actual-expected);tol=max(atol,rtol*abs(expected))
        res.append(dict(book=book,id=id,case=case,actual=[actual.real,actual.imag] if isinstance(actual,complex) else actual,
                        expected=[expected.real,expected.imag] if isinstance(expected,complex) else expected,
                        absolute_error=delta,tolerance=tol,passed=bool(math.isfinite(delta) and delta<=tol)))
    with tempfile.TemporaryDirectory(prefix='mylib-passives-') as w:
      wd=pathlib.Path(w)
      for book,cat in zip(books,cats):
        name=book.name
        caps=[r for k,r in cat.items() if k.startswith('C') and r.get('Sim Model Name')=='MY_LIB_C_RC']
        resist=[r for k,r in cat.items() if r.get('Sim Model Name') in ('MY_LIB_R_TCR','MY_LIB_IDEAL_R')]
        wsk=[r for r in cat.values() if r.get('Sim Model Name')=='MY_LIB_WSK2512']
        induct=[r for r in cat.values() if r.get('Sim Model Name')=='MY_LIB_INDUCTOR']
        meta.append(dict(book=name,capacitors=len(caps),resistors=len(resist),kelvin=len(wsk),inductors=len(induct)))
        for freq in sorted({r['DFTestFrequencyHz'] for r in caps}):
          rs=[r for r in caps if r['DFTestFrequencyHz']==freq]
          deck=[];expr=[]
          for r in rs:
            n=r['ID'];deck += [instance(r,['n'+n,'0']),f'I{n} 0 n{n} DC 0 AC 1'];expr+=[f'v(n{n})']
          for r,z in zip(rs,run(root,o.ngspice,rs,deck,expr,freq,20,wd,'caps_'+name+str(freq))):
            c=r['CapacitanceNominalF'];df=r['DissipationFactorMax'];Rin=min(1e10,r['InsulationTimeConstantMinS']/c)
            rr=df/(2*math.pi*freq*c);expected=1/(1/(rr+1/(2j*math.pi*freq*c))+1/Rin)
            check(name,r['ID'],'cap_value_vs_label',spice_num(r['Value']),c,1e-12,1e-24)
            check(name,r['ID'],'cap_ESR_field',r['EquivalentSeriesResistanceOhm'],rr,1e-10)
            check(name,r['ID'],'cap_Rins_field',r['InsulationResistanceMinOhm'],Rin,1e-10)
            if 'C0G' in r['Dielectric']:
              check(name,r['ID'],'NP0_DF_source',df,1/(400+20*c*1e12) if c<30e-12 else .001,1e-10)
              check(name,r['ID'],'NP0_frequency_source',freq,1e6 if c<=1e-9 else 1000,0,0)
            check(name,r['ID'],'cap_impedance_at_datasheet_frequency',z,expected,1e-6)
          # Leakage current at rated voltage. No DC breakdown is modeled.
          deck=[];expr=[]
          for r in rs:
            n=r['ID'];v=float(r['InsulationTestVoltageV'])
            deck += [instance(r,['n'+n,'0']),f'V{n} n{n} 0 {v}'];expr+=[f'i(v{n})']
          for r,i in zip(rs,run(root,o.ngspice,rs,deck,expr,None,20,wd,'capsdc_'+name+str(freq))):
            check(name,r['ID'],'cap_dc_leakage',-i,r['InsulationTestVoltageV']/r['InsulationResistanceMinOhm'],1e-5,1e-15)
        for temp in (-55,25,125,155):
          deck=[];expr=[]
          for r in resist:
            n=r['ID'];deck += [instance(r,['n'+n,'0']),f'I{n} 0 n{n} DC 0 AC 1'];expr+=[f'v(n{n})']
          for r,z in zip(resist,run(root,o.ngspice,resist,deck,expr,1000,temp,wd,'res_'+name+str(temp))):
            rv=spice_num(r['Value']);tc=0.0 if rv==0 else float(re.search(r'\d+',r['TCR'])[0])*1e-6
            expected=(rv if rv else .05)*(1+tc*(temp-25))
            check(name,r['ID'],f'res_impedance_{temp}C',z,expected,1e-6)
        # 1 A force current, high impedance external load across Kelvin sense pins.
        deck=[];expr=[]
        for r in wsk:
          n=r['ID'];ps=['p'+n,'sp'+n,'sm'+n,'0'];deck += [instance(r,ps),f'I{n} 0 p{n} 1',f'Rload{n} sp{n} sm{n} 1e9'];expr += [f'v(p{n})',f'v(sp{n},sm{n})']
        vals=run(root,o.ngspice,wsk,deck,expr,None,25,wd,'wsk_'+name)
        for r,(force,sense) in zip(wsk,zip(vals[::2],vals[1::2])):
          check(name,r['ID'],'kelvin_force_drop_1A',force,spice_num(r['Value']),1e-6)
          check(name,r['ID'],'kelvin_sense_drop_1A',sense,spice_num(r['Value']),1e-6)
        for r in induct:
          n=r['ID'];L=r['IND_L'];R=r['IND_RDC'];C=r['IND_CP'];Rp=r['IND_RP']
          check(name,n,'inductor_L_vs_catalog',L,r['InductanceuH']*1e-6,1e-10,1e-18)
          check(name,n,'inductor_Rdc_vs_catalog',R,r['DCResistanceTypOhm'],1e-10)
          check(name,n,'inductor_SRF_parameter',1/(2*math.pi*math.sqrt(L*C)),r['SelfResonantFrequencyMHz']*1e6,1e-8)
          deck=[instance(r,['n'+n,'0']),f'I{n} 0 n{n} DC 0 AC 1']
          for f in (1e6,r['SelfResonantFrequencyMHz']*1e6):
            w2=2*math.pi*f
            expected=R+1/(1/(1j*w2*L)+1/Rp+1j*w2*C+1/(1e9+1j*w2))
            z=run(root,o.ngspice,[r],deck,[f'v(n{n})'],f,25,wd,'ind_'+name+n+str(f))[0]
            check(name,n,'inductor_Z_'+str(f),z,expected,1e-6)
    report=dict(method='External ngspice; cached workbook parameters, independent analytical circuit equations, no native Altium or physical measurements',
      engine=subprocess.run([o.ngspice,'--version'],capture_output=True,text=True).stdout.splitlines()[:9],
      workbook_sha256={x.name:sha(x) for x in books},model_sha256={p.relative_to(root).as_posix():sha(p) for c in cats for p in {model(root,r) for r in c.values() if r.get('Sim Model Name') in ['MY_LIB_C_RC','MY_LIB_R_TCR','MY_LIB_IDEAL_R','MY_LIB_WSK2512','MY_LIB_INDUCTOR']}},
      inventory=meta,checks=len(res),passed=sum(x['passed'] for x in res),failed=[x for x in res if not x['passed']],results=res)
    o.output.parent.mkdir(exist_ok=True,parents=True);o.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='results'},ensure_ascii=False,indent=2))
    raise SystemExit(0 if not report['failed'] else 1)
if __name__=='__main__':main()
