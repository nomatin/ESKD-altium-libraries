#!/usr/bin/env python3
"""Read all exact STEP files with native OCCT; record low-level import notices.
BRepCheck validates transferred shapes, not a clean original STEP parser log."""
import argparse,collections,ctypes,gzip,io,json,os,re,sys,tempfile
from pathlib import Path
from OCP.STEPControl import STEPControl_Reader
from OCP.IFSelect import IFSelect_RetDone
def audit(root,records_path=None):
    data=json.loads((root/'data/models.json').read_text())
    unique={b['sha256']:(b,f['ref']) for f in data['footprints'].values() for b in f['models']}
    msg_types=collections.Counter();families=collections.Counter();flagged=[];nativecheckfails=0;bad=0;capturedfails=0;syntaxFiles=[];reasons=collections.Counter();reasonFiles=collections.Counter();records={}
    flush=ctypes.CDLL(None).fflush
    for _,(m,ref) in unique.items():
        raw=gzip.decompress((root/m['localUrl']).read_bytes());reader=STEPControl_Reader();old1=os.dup(1);old2=os.dup(2)
        try:
            with tempfile.TemporaryFile() as output:
                sys.stdout.flush();sys.stderr.flush();flush(None)
                os.dup2(output.fileno(),1);os.dup2(output.fileno(),2)
                status=reader.ReadStream('model.step',io.BytesIO(raw));flush(None)
                output.seek(0);stream=output.read().decode('utf-8','replace')
        finally:os.dup2(old1,1);os.dup2(old2,2);os.close(old1);os.close(old2)
        if status!=IFSelect_RetDone:bad+=1
        check=reader.WS().ModelCheckList(False);check.Start();reasons_here=set()
        while check.More():
            v=check.Value();nativecheckfails+=v.NbFails()
            for n in range(1,v.NbFails()+1):
                key=re.sub(r'([#=]?)[0-9]+',r'\1N',v.CFail(n))
                reasons[key]+=1;reasons_here.add(key)
            check.Next()
        if reasons_here:syntaxFiles.append(ref);reasonFiles.update(reasons_here)
        clean=re.sub(r'\x1b\[[0-9;]*m','',stream)
        lines=[l.strip() for l in clean.splitlines() if l.strip()]
        records[m["sha256"]]={"ref":ref,"transferredBRep":m.get("brep",{}).get("status"),"consoleNotice":bool(lines),"publicSyntaxMessages":sorted(reasons_here)}
        if lines:
            msg_types.update(lines);flagged.append(ref)
            family=re.sub(r'_(?:1|2)X[0-9]+$','',ref);families[family]+=1
            if m.get('brep',{}).get('status')!='valid':capturedfails+=1
    if records_path:records_path.write_text(json.dumps(records,ensure_ascii=False,indent=2))
    return {'verification':'native STEPControl_Reader.ReadStream output for every unique shipped payload, independently of WebGL and transferred-shape BRepCheck','nativeSTEPRead':len(unique),'failedRead':bad,'filesWithImportNotices':len(flagged),'familiesWithNotices':dict(families),'noticeTypes':dict(msg_types),'publicOCCTSyntacticChecklistFailures':nativecheckfails,'publicChecklistFilesWithDiagnostics':len(syntaxFiles),'topChecklistMessages':{k:{'entityOccurrences':n,'files':reasonFiles[k]} for k,n in reasons.most_common(5)},'noticeAndInvalidTransferredBRep':capturedfails,'sample':flagged[:4],'limits':'A console notice is not evidence that visible model detail is missing. A valid transferred BRep is not a clean source STEP-file certificate.'}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--out',type=Path,required=True);a.add_argument('--records',type=Path,help='Optional external per-sha diagnostic report');x=a.parse_args();d=audit(x.out,x.records);print(json.dumps(d,indent=2));sys.exit(bool(d['failedRead']))
