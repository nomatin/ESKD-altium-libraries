"""External ngspice small-signal loaded-resonance check on current ESKD/IEC rows.
Requires openpyxl. Run: python recheck_catalog.py --ngspice /path/to/ngspice --out report.json
No Altium or MixedSim. The exact numerical scenario is not a measured crystal characteristic.
"""
import argparse, csv, hashlib, json, math, pathlib, re, subprocess, tempfile
import openpyxl
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]
MODEL=HERE.parent/'MY_LIB_XTAL_BVD.ckt'

def catalog(p,sheet):
    w=openpyxl.load_workbook(p,read_only=True,data_only=True);s=w[sheet];it=s.values;h=next(it);result=[]
    for row in it:
        if not row[0]:continue
        d=dict(zip(h,row));id=d.get('ID',row[0]);f=d['FrequencyMHz'];cl=d['LoadCapacitancePf'];r=d['ESRMaxOhm'];c0=d['ShuntCapacitanceMaxPf'];cm=d['MotionalCapacitanceFf']
        assert d['Sim Model Name']=='MY_LIB_XTAL_BVD' and 'C0pF=@ShuntCapacitanceMaxPf' in d['Sim Netlist']
        result.append(dict(id=id,mpn=d['MPN'],frequency_MHz=f,CL_pF=cl,ESR_ohm=r,C0_pF=c0,Cm_fF=cm))
    return sorted(result,key=lambda r:r['id'])

def measure(ng,d):
    f,cl,r,c0,cm=[d[k] for k in ('frequency_MHz','CL_pF','ESR_ohm','C0_pF','Cm_fF')];freq=f*1e6;cond=2*2*math.pi*freq*(cl+c0)*1e-12*r
    if cond>=1:return dict(**d,status='INVALID_DOMAIN',condition=cond)
    with tempfile.TemporaryDirectory(prefix='bvd_check_') as t:
        p=pathlib.Path(t); path=p/'bench.cir'; outfile=p/'res.txt'
        path.write_text(f'BVD test {d["id"]}\nI1 0 n AC 1\nX1 n g 0 g MY_LIB_XTAL_BVD PARAMS: FnomMHz={f} CLpF={cl} RmOhm={r} C0pF={c0} CmfF={cm}\nRG g 0 1k\nCL n 0 {cl}p\n.include "{MODEL}"\n.control\nac lin 3 {freq-1} {freq+1}\nlet rez=real(v(n))\nlet imz=imag(v(n))\nset numdgt=16\nwrdata {outfile} rez imz\nquit\n.endc\n.end\n')
        proc=subprocess.run([ng,'-n','-b',str(path)],capture_output=True,text=True,cwd=p,timeout=30)
        log=proc.stdout+'\n'+proc.stderr
        if proc.returncode or not outfile.exists() or re.search(r'(?im)^\s*(?:fatal error|error:)',log):raise RuntimeError(log)
        a=[[float(x) for x in l.split()] for l in outfile.read_text().splitlines()]; assert len(a)==3 and len(a[1])==4
        obs_f,re_z,_,im_z=a[1];lo=a[0][-1];hi=a[-1][-1]
        ok=abs(obs_f-freq)<.001 and re_z>0 and abs(im_z)/re_z<1e-5 and lo*hi<0
        return dict(**d,condition=cond,zreal_ohm=re_z,zimag_ohm=im_z,imag_at_minus_1Hz=lo,imag_at_plus_1Hz=hi,status='PASS' if ok else 'FAIL')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--ngspice',default='ngspice');p.add_argument('--out',required=True,type=pathlib.Path);a=p.parse_args()
    ng=str(pathlib.Path(a.ngspice).resolve()) if pathlib.Path(a.ngspice).exists() else a.ngspice
    eskd=catalog(ROOT/'MY_LIB.xlsx','Кварцевые резонаторы');iec=catalog(ROOT/'MY_LIB_IEC.xlsx','IEC Crystals');assert eskd==iec
    results=[measure(ng,d) for d in eskd];count=len(results);passed=sum(r['status']=='PASS' for r in results)
    out=dict(engine=subprocess.run([ng,'--version'],capture_output=True,text=True).stdout.splitlines()[1],scope='External ngspice model scenarios for both catalog books; not measured crystal validation, no native MixedSim',model_sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),input_fields_sha256=hashlib.sha256(json.dumps(eskd,sort_keys=True).encode()).hexdigest(),catalog_equivalence=True,catalog_rows=2*count,summary=dict(count=count,passed=passed),data=results)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(out,indent=2)+'\n');print(f'{passed}/{count} unique rows PASS; ESKD and IEC inputs match ({2*count} rows)')
    return 0 if count==passed else 1
if __name__=='__main__': raise SystemExit(main())
