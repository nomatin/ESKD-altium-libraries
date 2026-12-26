#!/usr/bin/env python3
"""Run the historical TLV75533P stimuli/13 criteria in external ngspice CLI, without editing history."""
import argparse, ast, hashlib, json, pathlib, re, subprocess, tempfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--ngspice',default='ngspice');p.add_argument('--output',type=pathlib.Path,required=True)
p.add_argument('--model',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]/'MY_LIB_TLV75533P_DS.ckt')
p.add_argument('--suite',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parent/'test_datasheet.py')
a=p.parse_args()
source=a.suite.read_text();defs={}
for node in ast.parse(source).body:
    if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ('deck','checks'):
        defs[node.targets[0].id]=ast.literal_eval(node.value)
assert set(defs)=={'deck','checks'}
with tempfile.TemporaryDirectory(prefix='mylib_tlv_cli_') as t:
    bench=pathlib.Path(t)/'fixture.cir'
    bench.write_text(defs['deck']+f'\n.include "{a.model.resolve()}"\n.tran 0.5u 4m 0 0.5u\n'+
        ''.join(f'.meas tran {k} {v[0]}\n' for k,v in defs['checks'].items())+'.end\n')
    proc=subprocess.run([a.ngspice,'-n','-b',str(bench)],capture_output=True,text=True,timeout=60)
    log=proc.stdout+'\n'+proc.stderr
results={}
for k,(expr,lo,hi) in defs['checks'].items():
    m=re.search(rf'^\s*{k}\s*=\s*([-+0-9.eE]+)',log,re.M)
    v=float(m[1]) if m else None
    results[k]={'value':v,'min':lo,'max':hi,'passed':bool(v is not None and lo<=v<=hi)}
report={'engine':subprocess.run([a.ngspice,'--version'],capture_output=True,text=True).stdout.splitlines()[1].strip(),'method':'same historical TLV test deck and criteria, fresh external CLI; no native Altium',
        'model_sha256':hashlib.sha256(a.model.read_bytes()).hexdigest(),'suite_sha256':hashlib.sha256(a.suite.read_bytes()).hexdigest(),'checks':len(results),'passed':sum(v['passed'] for v in results.values()),'simulator_returncode':proc.returncode,'results':results}
a.output.parent.mkdir(exist_ok=True,parents=True);a.output.write_text(json.dumps(report,indent=2)+'\n');a.output.with_suffix('.log').write_text(log)
print(json.dumps(report,indent=2))
raise SystemExit(0 if proc.returncode==0 and report['checks']==report['passed'] else 1)
