#!/usr/bin/env python3
"""Real cold/warm, changed ref selection, changed binary and corrupt-cache test.
Works solely in a scratch directory. Does not change the supplied checkout."""
from __future__ import annotations
import argparse,collections,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False),encoding='utf-8')
def sig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def bundle_hash(out):
    files=[*sorted((out/'assets').rglob('*.svg')),*sorted((out/'assets').rglob('*.webp')),out/'data/graphics.json']
    return {f.relative_to(out).as_posix():sig(f) for f in files}
def run(work,cache,stage,repo,catalog,jobs):
    out=work/stage;write(out/'data/catalog.json',catalog); stats=work/(stage+'-stats.json')
    cmd=[sys.executable,str(HERE/'tools/build_graphics.py'),'--repo',str(repo),'--out',str(out),'--cache-dir',str(cache),'--jobs',str(jobs),'--stats',str(stats)]
    with (work/(stage+'.log')).open('wb') as log:
        proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT)
    if proc.returncode:
        raise RuntimeError(f'{stage} build failed: '+(work/(stage+'.log')).read_text()[-1600:])
    full=json.loads(stats.read_text());summary={'seconds':full['elapsedSeconds'],'hits':len(full['hitLibraries']),'rendered':len(full['renderedLibraries'])}
    if stage not in {'cold','warm'}:summary['renderedLibraries']=full['renderedLibraries']
    print(stage,summary,flush=True)
    return out,summary
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--repo',type=Path,required=True);a.add_argument('--catalog',type=Path,required=True)
    a.add_argument('--report',type=Path,required=True);a.add_argument('--jobs',type=int,default=3);a.add_argument('--work-parent',type=Path);a.add_argument('--retain-cache',type=Path)
    opt=a.parse_args();repo=opt.repo.resolve();cat=json.loads(opt.catalog.read_text());base_sha=cat['build']['commit']
    report={'sourceCommit':base_sha,'jobs':opt.jobs,'scope':'2D native artwork only; successive clean output directories, same host, local disk',
            'changedSourceFixture':'pre-fix native IEC diode library at 8c6950f^, original checkout left untouched. Corruption injection affects only disposable cache.'}
    if opt.work_parent:opt.work_parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='graphics-cache-check-',dir=opt.work_parent) as tmp:
        work=Path(tmp);cache=work/'cache'
        cold,v=run(work,cache,'cold',repo,cat,opt.jobs);report['cold']=v
        assert v['hits']==0 and v['rendered']>0
        n=v['rendered'];refhash=bundle_hash(cold);baseline=json.loads((cold/'data/graphics.json').read_text())
        warm,v=run(work,cache,'warm',repo,cat,opt.jobs);report['warm']=v
        assert v['hits']==n and v['rendered']==0 and bundle_hash(warm)==refhash
        report['byteIdenticalFilesIncludingManifest']=len(refhash);shutil.rmtree(warm)
        # One actual unique symbol + footprint selection is removed from the
        # transient derived catalog. The two workbooks and entry sources remain untouched.
        subcat={**cat,'entries':[r for r in cat['entries'] if r['id']!='U0008']}
        assert len(subcat['entries'])+1==len(cat['entries'])
        alt,v=run(work,cache,'changedRefs',repo,subcat,opt.jobs);report['changedRefs']=v
        expected={'Symbols/MY_LIB_IC.SchLib','Symbols/MY_LIB_IC_IEC.SchLib','Footprints/MY_LIB_IC.PcbLib'}
        assert set(v['renderedLibraries'])==expected and v['hits']==n-3
        g=json.loads((alt/'data/graphics.json').read_text())
        assert len(baseline['symbols'])-len(g['symbols'])==2 and len(baseline['footprints'])-len(g['footprints'])==1
        shutil.rmtree(alt)
        old='Symbols/MY_LIB_Semiconductors_IEC.SchLib';fixture=work/'source-fixture'
        for rel in baseline['sourceHashes']:
            dest=fixture/rel;dest.parent.mkdir(exist_ok=True,parents=True)
            if rel==old:
                raw=subprocess.check_output(['git','-C',str(repo),'show',f'8c6950f^:{rel}'])
                dest.write_bytes(raw)
            else:
                # Read-only fixture copy. No working source file is overwritten.
                try:os.link(repo/rel,dest)
                except OSError:shutil.copyfile(repo/rel,dest)
        assert sig(fixture/old)!=baseline['sourceHashes'][old]
        alt,v=run(work,cache,'changedSource',fixture,{**cat,'build':{**cat['build'],'commit':'qa-only-history-fixture'}},opt.jobs);report['changedSource']=v
        assert v['renderedLibraries']==[old] and v['hits']==n-1
        changed=bundle_hash(alt)
        imgs=[p for p in refhash if p.endswith(('.svg','.webp')) and changed[p]!=refhash[p]]
        if not imgs:raise AssertionError('Changed native diode graphic did not change any SVG/preview')
        report['changedSource']['changedSvgOrPreviewFiles']=len(imgs);shutil.rmtree(alt)
        # Preserve a clean cache for the optional local next build before corrupting a disposable copy.
        if opt.retain_cache:
            dest=opt.retain_cache.resolve();dest.mkdir(exist_ok=True,parents=True)
            for entry in cache.iterdir():
                if entry.is_dir() and len(entry.name)==64 and not (dest/entry.name).exists():shutil.copytree(entry,dest/entry.name)
        # Content hash verification must reject a single altered file even when
        # the count, key, receipt and all other SVGs are still present.
        target=next((e for e in cache.iterdir() if (e/'receipt.json').is_file() and any(
            x['library']=='Symbols/MY_LIB_Resistors.SchLib' for x in json.loads((e/'receipt.json').read_text())['records'].values())))
        filename=next(k for k in json.loads((target/'receipt.json').read_text())['sha256'] if k.endswith('.svg'))
        with (target/filename).open('ab') as b:b.write(b'<!-- corrupt cache fixture -->')
        clean,v=run(work,cache,'corruptCache',repo,cat,opt.jobs);report['corruptCache']=v
        assert v['renderedLibraries']==['Symbols/MY_LIB_Resistors.SchLib'] and v['hits']==n-1 and bundle_hash(clean)==refhash
    report['pass']=True;write(opt.report,report)
if __name__=='__main__':main()
