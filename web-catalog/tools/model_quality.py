#!/usr/bin/env python3
"""Check STEP read/transfer diagnostics AND transferred BRep (not a fit/DFM claim).

OCCT's low-level STEP parser sometimes reports errors through its C++ output
without adding them to the exposed Interface_CheckIterator. Each worker captures
that independent diagnostic channel, as well as native checklists, stage by
stage. A successful transfer/valid BRep is deliberately separate from a clean
source read. No claim is made about whole-file STEP semantic conformance.
"""
import argparse
import collections
import concurrent.futures
import ctypes
import gzip
import hashlib
import io
import json
import math
import os
import re
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def native_call(func):
    """Keep exact native stdout/stderr messages from one OCCT operation.

    This is only used inside single-job *processes*, never a thread pool.
    Native/stdio output is not caught by Python's redirect_stdout. Restore the
    process file descriptors even when the OCCT operation raises.
    """
    flush = ctypes.CDLL(None).fflush
    old_out, old_err = os.dup(1), os.dup(2)
    result, exception = None, None
    try:
        with tempfile.TemporaryFile() as output:
            sys.stdout.flush(); sys.stderr.flush(); flush(None)
            os.dup2(output.fileno(), 1); os.dup2(output.fileno(), 2)
            try:
                result = func()
            except Exception as exc:
                exception = f'{type(exc).__name__}: {exc}'
            finally:
                sys.stdout.flush(); sys.stderr.flush(); flush(None)
                output.seek(0)
                raw = output.read().decode('utf-8', 'replace')
    finally:
        os.dup2(old_out, 1); os.dup2(old_err, 2)
        os.close(old_out); os.close(old_err)
    # Strip terminal styling, not the diagnostic text or its occurrence count.
    lines = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', raw).splitlines()
    count = collections.Counter(line.strip() for line in lines if line.strip())
    return result, [{'message': line, 'count': n} for line, n in sorted(count.items())], exception


def checks(get_iterator):
    """Use OCCT public API; message types remain failures versus warnings."""
    result = {'status': 'complete', 'failures': 0, 'warnings': 0, 'messages': []}
    counts = collections.Counter()
    try:
        iterator = get_iterator()
        iterator.Start()
        while iterator.More():
            check = iterator.Value()
            result['failures'] += check.NbFails()
            result['warnings'] += check.NbWarnings()
            for i in range(1, check.NbFails() + 1):
                counts['failure', check.CFail(i)] += 1
            for i in range(1, check.NbWarnings() + 1):
                counts['warning', check.CWarning(i)] += 1
            iterator.Next()
    except Exception as exc:
        result.update(status='unavailable', reason=f'{type(exc).__name__}: {exc}')
    result['messages'] = [{'severity': severity, 'message': message, 'count': n}
                          for (severity, message), n in sorted(counts.items())]
    return result


def not_run():
    return {'status': 'not-run', 'failures': 0, 'warnings': 0, 'messages': []}


def reported(check):
    return bool(check['failures'] or check['warnings'] or check.get('nativeMessages'))


def inspect_step(args):
    h, path, cache, ck = args
    dest = cache / f'{h}.{ck}.json'
    if dest.exists():
        try:
            marker = json.loads(dest.read_bytes()); value = marker['value']
            if (marker['input'] == h and marker['engine'] == ck
                and marker['sha256'] == hashlib.sha256(canonical_json(value)).hexdigest()
                and value.get('status') in ('valid', 'invalid')
                and value['diagnostics']['status'] in ('clear', 'reported')
                and len(value.get('boundsMm', [])) == 6 and all(math.isfinite(v) for v in value['boundsMm'])):
                return h, value
        except (OSError, ValueError, TypeError, KeyError):
            pass

    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    raw = gzip.decompress(path.read_bytes()); actual = hashlib.sha256(raw).hexdigest()
    if h != actual:
        raise ValueError(f'Corrupt STEP: {path.name}')
    reader = STEPControl_Reader()

    read_status, read_messages, read_exception = native_call(
        lambda: reader.ReadStream('catalog.step', io.BytesIO(raw)))
    read = {'status': read_status.name if read_status is not None else 'exception',
            'nativeMessages': read_messages,
            'unresolvedReferenceMessages': sum(x['count'] for x in read_messages
                                               if 'unresolved reference' in x['message'].casefold())}
    if read_exception is not None:
        read['exception'] = read_exception
    syntax, transfer = not_run(), {**not_run(), 'rootsTransferred': 0, 'nativeMessages': []}
    transfer_exception = None
    res = {'status': 'unreadable', 'reason': 'OCCT STEPControl read failed'}
    if read_status == IFSelect_RetDone:
        # Syntactic only, exactly the public loaded-model read checklist. A
        # separate complete STEP schema/semantic validation is NOT performed.
        syntax = checks(lambda: reader.WS().ModelCheckList(False))
        roots, transfer_messages, transfer_exception = native_call(reader.TransferRoots)
        transfer = checks(lambda: reader.WS().TransferReader().LastCheckList())
        transfer.update(rootsTransferred=int(roots or 0), nativeMessages=transfer_messages)
        if transfer_exception is not None:
            transfer['exception'] = transfer_exception
        if roots:
            try:
                sh = reader.OneShape()
                if sh.IsNull():
                    raise ValueError('Empty STEP shape')
                bb = Bnd_Box(); BRepBndLib.AddOptimal_s(sh, bb, False, False)
                bounds = [round(x, 6) for x in bb.Get()]
                exp = TopExp_Explorer(sh, TopAbs_SOLID); n = 0
                while exp.More():
                    n += 1; exp.Next()
                res = {'status': 'valid' if BRepCheck_Analyzer(sh, True).IsValid() else 'invalid',
                       'boundsMm': bounds, 'solids': n}
            except Exception as exc:
                res = {'status': 'unreadable', 'reason': str(exc)}
        else:
            res['reason'] = 'OCCT STEPControl transfer failed'

    read_complete = read_status == IFSelect_RetDone and syntax['status'] == 'complete'
    transfer_complete = transfer['status'] == 'complete' and bool(transfer['rootsTransferred']) and transfer_exception is None
    source_reports = bool(read_messages or reported(syntax))
    transfer_reports = reported(transfer)
    def diagnostic_status(complete, reports):
        return ('reported' if reports else 'clear') if complete else 'unavailable'
    res['diagnostics'] = {
        'status': diagnostic_status(read_complete and transfer_complete, source_reports or transfer_reports),
        'sourceStatus': diagnostic_status(read_complete, source_reports),
        'transferStatus': diagnostic_status(transfer_complete, transfer_reports),
        'reader': read, 'syntax': syntax, 'transfer': transfer}

    marker = {'input': h, 'engine': ck, 'sha256': hashlib.sha256(canonical_json(res)).hexdigest(), 'value': res}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.brep-', delete=False) as t:
        t.write(json.dumps(marker, ensure_ascii=False).encode()); name = t.name
    os.replace(name, dest)
    return h, res


def summarize(results):
    ds = [x['diagnostics'] for x in results.values()]
    return {
        'method': 'STEPControl_Reader.ReadStream native stdout/stderr; WS().ModelCheckList(False); TransferRoots native stdout/stderr; TransferReader().LastCheckList()',
        'filesWithReaderMessages': sum(bool(x['reader']['nativeMessages']) for x in ds),
        'filesWithUnresolvedReference': sum(bool(x['reader']['unresolvedReferenceMessages']) for x in ds),
        'filesWithSyntaxDiagnostics': sum(reported(x['syntax']) for x in ds),
        'syntaxFailures': sum(x['syntax']['failures'] for x in ds),
        'syntaxWarnings': sum(x['syntax']['warnings'] for x in ds),
        'filesWithSourceDiagnostics': sum(bool(x['reader']['nativeMessages'] or reported(x['syntax'])) for x in ds),
        'filesWithTransferDiagnostics': sum(reported(x['transfer']) for x in ds),
        'transferFailures': sum(x['transfer']['failures'] for x in ds),
        'transferWarnings': sum(x['transfer']['warnings'] for x in ds),
        'filesWithAnyDiagnostics': sum(bool(x['reader']['nativeMessages'] or reported(x['syntax']) or reported(x['transfer'])) for x in ds),
        'unavailable': sum(x['status'] == 'unavailable' for x in ds),
        'limit': 'No reported diagnostic is not whole-file semantic validation. Source/transfer diagnostics are distinct from BRepCheck validity.'}


def annotate(footprint, results):
    """Preserve native/proxy notes and put specific diagnostics on the card."""
    def note(message):
        original = footprint.get('note', '')
        if message not in original:
            footprint['note'] = (original + ' ' + message).strip()
    ds = [x['diagnostics'] for x in results]
    if any(x['status'] != 'valid' for x in results):
        note('OCCT обнаружил дефект B-Rep: модель только для визуального просмотра.'
             if any(x['status'] == 'invalid' for x in results)
             else 'Нативный OCCT не смог проверить исходную модель: только визуальный просмотр.')
    if any(x['reader']['unresolvedReferenceMessages'] for x in ds):
        note('При чтении исходного STEP OCCT сообщил о неразрешённой ссылке. Это не доказывает потерю геометрии.')
    if any(x['reader']['nativeMessages'] and not x['reader']['unresolvedReferenceMessages'] for x in ds):
        note('OCCT сообщил о замечаниях при чтении исходного STEP.')
    if any(reported(x['syntax']) for x in ds):
        note('OCCT сообщил о синтаксических замечаниях исходного STEP.')
    if any(reported(x['transfer']) for x in ds):
        note('OCCT зарегистрировал замечания при преобразовании STEP в геометрию.')
    if any(x['status'] == 'unavailable' for x in ds):
        note('Диагностика чтения или переноса STEP неполна.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--jobs', type=int, default=3)
    a = p.parse_args()
    man = a.out / 'data/models.json'; d = json.loads(man.read_bytes()); step = {}
    for f in d['footprints'].values():
        for m in f['models']:
            step[m['sha256']] = a.out / m['localUrl']
    ver = version('cadquery-ocp')
    ck = hashlib.sha256(Path(__file__).read_bytes() + ver.encode()).hexdigest()[:14]
    jobs = [(h, path, a.cache / 'brep', ck) for h, path in step.items()]
    with concurrent.futures.ProcessPoolExecutor(max(1, a.jobs)) as pool:
        results = dict(pool.map(inspect_step, jobs, chunksize=2))
    for f in d['footprints'].values():
        for m in f['models']:
            m['brep'] = results[m['sha256']]
        annotate(f, [m['brep'] for m in f['models']])
    counts = {key: sum(v['status'] == key for v in results.values()) for key in ('valid', 'invalid', 'unreadable')}
    diag = summarize(results)
    d['build']['brepQuality'] = {'checker': f'cadquery-ocp {ver} BRepCheck_Analyzer', 'counts': counts, 'sourceDiagnostics': diag}
    # Same-directory atomic replacement prevents a partial JSON on interruption.
    with tempfile.NamedTemporaryFile(dir=man.parent, prefix='.model-quality-', delete=False) as t:
        t.write(json.dumps(d, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()); name = t.name
    os.replace(name, man)
    print('BRep, unique STEP', counts, flush=True)
    print('STEP read/transfer diagnostics', json.dumps(diag, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
