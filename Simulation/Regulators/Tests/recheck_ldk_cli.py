"""Run the unchanged LDK acceptance criteria using external ngspice CLI.
Example: python recheck_ldk_cli.py --ngspice /path/to/ngspice --out-dir /tmp/ldk_recheck
No Altium or MixedSim. Saved historical Windows outputs are not overwritten.
"""
import argparse, sys, pathlib, tempfile, subprocess, json, hashlib, re
import test_ldk_ngspice as suite


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ngspice', default='ngspice'); p.add_argument('--out-dir', required=True, type=pathlib.Path); args = p.parse_args()
    ng = str(pathlib.Path(args.ngspice).resolve()) if pathlib.Path(args.ngspice).exists() else args.ngspice
    out = args.out_dir.resolve(); out.mkdir(parents=True, exist_ok=True)
    if out == suite.RESULTS.resolve(): raise ValueError('Use a new output directory to avoid overwriting history')
    def simulate(deck, commands, vectors, timeout=180, title='ldk'):
        with tempfile.TemporaryDirectory(prefix='ldk_cli_') as t:
            path = pathlib.Path(t); file = path/'bench.cir'; controls = []
            # DLL names local internal nodes p.soft/s.soft; CLI uses v(xp.soft)/v(xs.soft).
            names = {v: 'v(x'+v+')' if v.endswith('.soft') else v for v in vectors}
            # For no-EN packages the original suite requests absent en_s but does not use it.
            if 'en_s' in names and not any(l.startswith('VEN_s ') for l in deck): del names['en_s']
            for i,(v,n) in enumerate(names.items()): controls.append(f'wrdata {path/("vec"+str(i)+".dat")} {n}')
            lines = [title]+[l for l in deck if l.strip().lower()!='.end']+['.control','set wr_vecnames','set wr_singlescale','set numdgt=16']+commands+controls+['quit','.endc','.end']
            file.write_text('\n'.join(lines)+'\n')
            proc = subprocess.run([ng,'-n','-b',str(file)],capture_output=True,text=True,cwd=path,timeout=timeout)
            logs=(proc.stdout+'\n'+proc.stderr).splitlines(); vv={v:None for v in vectors}
            for i,v in enumerate(names):
                f=path/('vec'+str(i)+'.dat')
                if not f.exists(): continue
                vals=[[float(x) for x in l.split()] for l in f.read_text().splitlines()[1:] if l.strip()]
                if vals: vv[v]=dict(kind='real',re=[r[-1] for r in vals],im=[0.0]*len(vals))
            return dict(rc=proc.returncode,log=logs,analyses=commands,vectors=vv)
    suite.B.simulate=simulate; suite.RESULTS=out; rc=suite.main()
    result=out/'ngspice_ldk_acceptance.json'; d=json.loads(result.read_text())
    d['engine']=subprocess.run([ng,'--version'],capture_output=True,text=True).stdout.splitlines()[1].strip()+' CLI; original test criteria'
    d['spec_sha256']=hashlib.sha256(suite.SPEC.read_bytes()).hexdigest()
    d['suite_sha256']=hashlib.sha256(pathlib.Path(suite.__file__).read_bytes()).hexdigest()
    d['bridge_sha256']=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()
    d['scope']='Fresh external ngspice CLI; no native MixedSim run; historical evidence untouched'
    result.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n');return rc
if __name__ == '__main__': raise SystemExit(main())
