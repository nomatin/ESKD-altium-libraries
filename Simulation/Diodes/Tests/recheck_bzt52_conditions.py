"""Standalone external ngspice check at actual BZT52 datasheet currents.
Does not invoke Altium or MixedSim. Source limits live in the adjacent JSON.
Run: python recheck_bzt52_conditions.py --ngspice /path/to/ngspice --out report.json
"""
import argparse, hashlib, json, pathlib, re, subprocess, tempfile

HERE = pathlib.Path(__file__).resolve().parent


def probe(ng, model, stimulus, vector, temp=25):
    with tempfile.TemporaryDirectory(prefix='bzt52_') as t:
        d = pathlib.Path(t); path = d/'bench.cir'; result = d/'vector.dat'
        sub = re.search(r'^\.SUBCKT (\S+)', model, re.I | re.M)[1]
        path.write_text(f'BZT52 check\n.temp {temp}\n{stimulus}\nX1 0 k {sub}\n' + model + f'\n.control\nop\nset numdgt=16\nwrdata {result} {vector}\nquit\n.endc\n.end\n')
        p = subprocess.run([ng, '-n', '-b', str(path)], cwd=d, capture_output=True, text=True, timeout=30)
        log = p.stdout + '\n' + p.stderr
        if p.returncode != 0 or not result.exists() or 'No. of Data Rows : 1' not in log or re.search(r'(?im)^\s*(?:fatal error|error:)',log):
            raise RuntimeError(log)
        values = [float(x) for x in result.read_text().split()]
        if len(values) != 2:
            raise RuntimeError('Unexpected vector data: ' + str(values))
        return values[-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ngspice', default='ngspice'); ap.add_argument('--out', type=pathlib.Path, required=True)
    args = ap.parse_args(); ng = args.ngspice
    if pathlib.Path(ng).exists(): ng = str(pathlib.Path(ng).resolve())
    inputs = HERE/'bzt52_corrected_conditions.json'; data = json.loads(inputs.read_text()); rows = []
    for r in data['models']:
        p = HERE.parent/f'MY_LIB_{r["id"]}_D.ckt'; model = p.read_text()
        def v(i, t=25): return probe(ng, model, f'I1 0 k {i:.12g}', 'v(k)', t)
        def rdif(i): return (v(i*1.01)-v(i*.99))/(.02*i)
        nominal = v(.002); sz = (v(.005, 26)-v(.005))*1e3
        ro = rdif(r['ilo']); hi = rdif(r['ihi']); ir = abs(probe(ng, model, f'V1 k 0 {r["vr"]:g}', 'i(v1)'))
        target = (r['szlo']+r['szhi'])/2
        checks = [r['vmin'] <= nominal <= r['vmax'], abs(nominal-r['v']) <= .001, r['szlo'] <= sz <= r['szhi'], abs(sz-target) <= .001, 0 < ro <= r['rlo'], 0 < hi <= r['rhi'], ir <= 5e-8]
        rows.append(dict(id=r['id'],model_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),VZ_2mA_V=nominal,SZ_5mA_mV_K=sz,rdif_low_ohm=ro,rdif_high_ohm=hi,IR_A=ir,passed=all(checks),checks=checks))
    out=dict(engine=subprocess.run([ng,'--version'],capture_output=True,text=True).stdout.splitlines()[1],spec_sha256=hashlib.sha256(inputs.read_bytes()).hexdigest(),scope='External ngspice model check, not measured characteristics or MixedSim validation',count=len(rows),passed=sum(x['passed'] for x in rows),rows=rows)
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(out,indent=2)+'\n')
    print(f'{out["passed"]}/{out["count"]} models PASS')
    return 0 if out['count']==out['passed'] else 1

if __name__ == '__main__': raise SystemExit(main())
