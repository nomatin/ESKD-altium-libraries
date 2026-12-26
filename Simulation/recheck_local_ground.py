#!/usr/bin/env python3
"""Verify local-reference invariance in 74HC1G08, TLV75533P, all seven LDK subcircuits.
Standalone ngspice CLI; no native Altium. Model names/positional ports unchanged.
"""
import argparse, hashlib, json, pathlib, re, subprocess, tempfile

def simulate(ng,model,body,offset):
 with tempfile.TemporaryDirectory(prefix='mylib_localground_') as tmp:
    t=pathlib.Path(tmp);out=t/'values.txt';deck=t/'test.cir'
    deck.write_text(f'local-ground reference invariance\n.include "{model}"\nVg ret 0 {offset}\n'+body+
                    f'\n.temp 25\n.control\nop\nset wr_singlescale\nset numdgt=16\nwrdata {out} v(y,ret) i(vg)\nquit\n.endc\n.end\n')
    p=subprocess.run([ng,'-n','-b',str(deck)],capture_output=True,text=True,timeout=30)
    log=p.stdout+'\n'+p.stderr
    if not out.exists() or p.returncode or re.search(r'^\s*(error|fatal error)',log,re.I|re.M):
        raise RuntimeError(log)
    if 'Using transient op' in log or 'Transient op failed' in log:
        raise RuntimeError('Non-physical OP fallback: '+log)
    return list(map(float,out.read_text().split()))[1:]

def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);a.add_argument('--ngspice',default='ngspice');a.add_argument('--output',type=pathlib.Path,required=True);a.add_argument('--baseline',type=pathlib.Path)
 o=a.parse_args();root=o.root.resolve()
 logic='Simulation/Logic/MY_LIB_74HC1G08_DS.ckt';ldk='Simulation/Regulators/MY_LIB_LDK_REGULATORS_DS.ckt';tlv='Simulation/Regulators/MY_LIB_TLV75533P_DS.ckt'
 cases=[]
 for v in (2,3.3,5,6):
  for aa,bb in ((0,0),(0,1),(1,0),(1,1)):
   body=f'Vs vin ret {v}\nVa a ret {aa*v}\nVb b ret {bb*v}\nX1 b a ret y vin MY_LIB_74HC1G08_DS\nRload y ret 100k'
   cases.append((logic,f'AND {v}V {aa}{bb}',body,0 if not aa*bb else v,'logic_high' if aa*bb else 'logic_low'))
 for m,port,kind in [
  ('MY_LIB_TLV75533P_DS','vin ret en y','fixed_en'),
  ('MY_LIB_LDK220_FIXED_DS','vin ret en y','fixed_en'),
  ('MY_LIB_LDK220_ADJ_DS','vin ret en adj y','adj'),
  ('MY_LIB_LDK220_SOT89_DS','y ret vin','fixed'),
  ('MY_LIB_LDK320_FIXED_DS','vin ret en y','fixed_en'),
  ('MY_LIB_LDK320_ADJ_DS','vin ret en adj y','adj'),
  ('MY_LIB_LDK320_SOT89_STD_DS','y ret vin','fixed'),
  ('MY_LIB_LDK320_SOT89_D_DS','ret vin y','fixed')]:
   for enable in (0,1) if kind!='fixed' else (1,):
    src=tlv if 'TLV' in m else ldk
    body=f'Vs vin ret 5\nVen en ret {5*enable}\nX1 {port} {m}\nCout y ret 1u\nRload y ret 100'
    if kind=='adj':
      vref=1.185 if '220' in m else 1.2
      body+=f'\nRupper y adj {(3.3/vref-1)*10000}\nRlower adj ret 10000'
    cases.append((src,m+f' EN={enable}',body,3.3 if enable else 0,'reg_on' if enable else 'reg_off'))
 results=[]
 for path,case,body,target,kind in cases:
   p=root/path
   ref=simulate(o.ngspice,p,body,0)[0]
   for offset in (-3,0,2,5):
     v,i=simulate(o.ngspice,p,body,offset)
     if kind=='logic_high':functional=v>0.95*target
     elif kind=='logic_low':functional=abs(v)<0.1
     elif kind=='reg_on':functional=abs(v-target)<0.1
     else:functional=abs(v)<0.1
     rr=dict(model=path,case=case,local_ground_offset_v=offset,vout_relative_v=v,reference_v=ref,external_ground_current_a=i,
          passed=bool(functional and abs(v-ref)<1e-6 and abs(i)<1e-9))
     if o.baseline:
       try:
        vb,ib=simulate(o.ngspice,(o.baseline/path).resolve(),body,offset);rr.update(baseline_vout_relative_v=vb,baseline_external_ground_current_a=ib)
       except RuntimeError as err:rr['baseline_error']=str(err)[-600:]
     results.append(rr)
 report=dict(engine=subprocess.run([o.ngspice,'--version'],capture_output=True,text=True).stdout.splitlines()[1].strip(),method='Local reference changes; actual output and KCL invariance, functional DC checks. No native Altium or physical measurements.',model_sha256={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in (logic,ldk,tlv)},checks=len(results),passed=sum(x['passed'] for x in results),failed=[x for x in results if not x['passed']],results=results)
 o.output.parent.mkdir(exist_ok=True,parents=True);o.output.write_text(json.dumps(report,indent=2)+'\n');print({k:v for k,v in report.items() if k!='results'})
 raise SystemExit(0 if not report['failed'] else 1)
if __name__=='__main__':main()
