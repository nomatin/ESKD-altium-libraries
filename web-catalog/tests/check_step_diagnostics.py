#!/usr/bin/env python3
"""Pinned native STEP diagnostic regression for the 2026-12-30 source snapshot.

Only copies eleven existing payloads to a temporary directory. Test values are
observed OCCT 7.8.1.1.post1 results, NOT hardcoded into generation. Does not edit
source CAD or original generated assets; no browser and no network.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
from model_quality import inspect_step

# BRep, source read, transfer, unresolved reference messages, syntactic API
# failures, transfer API warnings. The five unresolved-reference source
# families and separate syntactic failures were independently observed.
EXPECTED = {
    'CONNFLY_DS1023_1X27': ('valid', 'reported', 'clear', 1, 0, 0),
    'ST_SOT23-5L': ('valid', 'reported', 'clear', 1, 0, 0),
    'RW-16': ('valid', 'reported', 'clear', 1, 0, 0),
    'SSOP-20_5.3x7.2_0.65': ('valid', 'reported', 'clear', 1, 0, 0),
    'SOT353-1': ('valid', 'reported', 'clear', 1, 0, 0),
    'Murata_BLM21PG_2012_Reflow': ('valid', 'reported', 'reported', 0, 5, 3),
    'JST_XH_B6B-XH-AM': ('valid', 'reported', 'reported', 0, 170, 2),
    'USB4720-03-A_GCT': ('invalid', 'clear', 'reported', 0, 0, 300),
    'USB4145-03-0170-C_GCT': ('invalid', 'clear', 'reported', 0, 0, 258),
    'USB4216-03-A_GCT': ('valid', 'clear', 'reported', 0, 0, 13),
    'YAGEO_RC0805': ('valid', 'clear', 'clear', 0, 0, 0),
}


def run(root):
    source = json.loads((root / 'data/models.json').read_text())
    selected = {fid: foot for fid, foot in source['footprints'].items() if foot['ref'] in EXPECTED}
    assert len(selected) == len(EXPECTED), 'Pinned regression fixtures missing from source manifest'
    with tempfile.TemporaryDirectory(prefix='step-quality-test-') as tmp:
        p = Path(tmp); dist = p / 'dist'; cache = p / 'cache'; (dist / 'data').mkdir(parents=True)
        man = dist / 'data/models.json'
        d = {**source, 'footprints': selected}
        for f in selected.values():
            assert len(f['models']) == 1
            for m in f['models']:
                target = dist / m['localUrl']; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / m['localUrl'], target)
        man.write_text(json.dumps(d), encoding='utf-8')
        command = [sys.executable, str(TOOLS / 'model_quality.py'), '--out', str(dist), '--cache', str(cache), '--jobs', '2']
        subprocess.run(command, check=True)
        result = json.loads(man.read_bytes())
        observed = {}
        for f in result['footprints'].values():
            r = f['models'][0]['brep']; di = r['diagnostics']
            observed[f['ref']] = (r['status'], di['sourceStatus'], di['transferStatus'],
                                 di['reader']['unresolvedReferenceMessages'], di['syntax']['failures'],
                                 di['transfer']['warnings'])
            if di['reader']['unresolvedReferenceMessages']:
                assert 'неразрешённой ссылке' in f['note']
        assert observed == EXPECTED, observed
        first = man.read_bytes()
        receipts = {path: path.stat().st_mtime_ns for path in (cache / 'brep').glob('*.json')}
        subprocess.run(command, check=True)
        assert all(path.stat().st_mtime_ns == mtime for path, mtime in receipts.items())
        assert first == man.read_bytes(), 'Repeated diagnostics changed manifest/note'
        # Fail-safe behaviour: no synthetic data enters the catalogue. It is
        # only a local parser fixture, used to assert failed read semantics.
        raw = b'This deliberately malformed synthetic test is not a STEP file.\n'
        h = hashlib.sha256(raw).hexdigest(); bad = p / f'{h}.step.gz'; bad.write_bytes(gzip.compress(raw))
        _, broken = inspect_step((h, bad, cache / 'bad', 'test'))
        assert broken['status'] == 'unreadable'
        diagnostics = broken['diagnostics']
        assert diagnostics['status'] == 'unavailable'
        assert diagnostics['reader']['nativeMessages'] and diagnostics['transfer']['status'] == 'not-run'
        return {'observed': observed, 'aggregates': result['build']['brepQuality'],
                'cacheIdempotent': True, 'invalidSyntheticReadReported': True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    evidence = run(args.dist.resolve())
    if args.report:
        args.report.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('PASS: 11 exact STEP sources, 2 invalid BRep, parser and independent syntax reports, transfer reports, warm cache, and failed-read status')
