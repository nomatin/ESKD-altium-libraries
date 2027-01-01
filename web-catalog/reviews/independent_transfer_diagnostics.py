#!/usr/bin/env python3
"""Independent per-STEP replay of public OCCT validation/transfer checklists.
Private workspace sidecar records numeric counts only. No library modifications."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import collections,contextlib,gzip,io,json,os,sys
def one(args):
    h,name=args
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    # Native read-console notices are verified separately by the isolated raw-logger test.
    raw=gzip.decompress(Path(name).read_bytes());r=STEPControl_Reader()
    if r.ReadStream('reference.step',io.BytesIO(raw))!=IFSelect_RetDone:raise ValueError(h)
    def checklist(it):
        it.Start();f=w=0
        while it.More():
            current=it.Value();f+=current.NbFails();w+=current.NbWarnings();it.Next()
        return [f,w]
    s=checklist(r.WS().ModelCheckList(False));roots=r.TransferRoots();t=checklist(r.WS().TransferReader().LastCheckList())
    return h,dict(read=s,transfer=t,roots=int(roots))
def audit(root,oracle):
    manifest=json.loads((root/'data/models.json').read_text());xs={m['sha256']:m for v in manifest['footprints'].values() for m in v['models']};jobs=[(h,str(root/m['localUrl'])) for h,m in xs.items()]
    with ProcessPoolExecutor(max_workers=2) as pool:a=dict(pool.map(one,jobs,chunksize=4))
    oracle.write_text(json.dumps(a,sort_keys=True));return a
def compare(root,oracle,raw):
    m=json.loads((root/'data/models.json').read_text());xs={b['sha256']:b for v in m['footprints'].values() for b in v['models']};ref=json.loads(oracle.read_text());log=json.loads(raw.read_text());assert set(xs)==set(ref)==set(log)
    fails=[];cnt=collections.Counter()
    for h,v in xs.items():
        d=v['brep']['diagnostics'];s=d['syntax'];t=d['transfer'];r=d['reader'];want=ref[h]
        actual={'read':[s['failures'],s['warnings']],'transfer':[t['failures'],t['warnings']],'roots':t['rootsTransferred']}
        expect_notice=int(log[h]['consoleNotice']);n=r['unresolvedReferenceMessages'];cnt['SHAchecked']+=1
        if n:cnt['withLowLevelUnresolvedReference']+=1
        if s['failures']:cnt['withPublicSyntaxFailures']+=1
        if s['warnings']:cnt['withPublicSyntaxWarnings']+=1
        if t['failures']:cnt['withTransferFailures']+=1
        if t['warnings']:cnt['withTransferWarnings']+=1
        if actual!=want or expect_notice!=n:fails.append({'file':v['source']['filename'],'got':actual,'want':want,'notices':n,'wantedNotices':expect_notice})
    return {'verification':'all native console unresolved references, per-file public syntax + transfer counters and native root counts compared independently, with exact SHA identities','counts':dict(cnt),'failures':fails,'limits':'Neither reader diagnostics nor their absence certify dimensioning or use in production.'}
if __name__=='__main__':
    a=ArgumentParser(description=__doc__);a.add_argument('--out',type=Path,required=True);a.add_argument('--oracle',type=Path,required=True);a.add_argument('--read-records',type=Path);x=a.parse_args()
    if x.read_records:
        d=compare(x.out,x.oracle,x.read_records);print(json.dumps(d,indent=2));sys.exit(bool(d['failures']))
    else:
        d=audit(x.out,x.oracle);print(json.dumps({'SHAchecked':len(d),'allRead':all(v['roots'] for v in d.values())}))
