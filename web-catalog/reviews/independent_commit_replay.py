#!/usr/bin/env python3
"""Simulate local push events in a throwaway clone. No push, no remote access.
The synthetic QA row is never added to the real checkout or published site."""
import argparse,copy,hashlib,io,json,re,subprocess,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
def replay(repo, scratch, new_art=False):
 def cmd(*args,cwd=None):
    run=subprocess.run(list(map(str,args)),cwd=cwd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if run.returncode:raise RuntimeError('Command failed: '+str(args[:3])+'\n'+run.stdout[-1800:])
    return run.stdout.strip()
 # Force a local filesystem clone, and immediately disable push transport.
 with tempfile.TemporaryDirectory(prefix='catalog-commit-replay-',dir=scratch) as tmp:
    t=Path(tmp);testrepo=t/'repo'
    cmd('git','clone','--quiet','--shared','--local','--no-checkout',repo,testrepo)
    git=lambda *a:cmd('git','-C',testrepo,*a)
    current=cmd('git','-C',repo,'rev-parse','HEAD');git('checkout','-q','--detach',current)
    git('remote','set-url','origin','https://github.com/nomatin/ESKD-altium-libraries.git');git('remote','set-url','--push','origin','DISABLED_NO_PUBLISH')
    # The following local test commits are transient and never leave the temp clone.
    git('config','user.name','Local catalog QA');git('config','user.email','qa@localhost')
    baseline='VD0025';newid='VD9000'
    generator=repo/'web-catalog/tools/build_catalog.py'
    def value(c):
        return c.find('{*}is/{*}t') if c.get('t')=='inlineStr' else c.find('{*}v')
    def string(c):
        v=value(c)
        return v.text if v is not None else None
    def patch(name,operation,sheetnames=('Диоды','IEC Diodes'),source_id=baseline,created_id=newid,fields=None):
        path=testrepo/name;raw=path.read_bytes()
        from io import BytesIO
        new=BytesIO()
        with ZipFile(BytesIO(raw)) as z,ZipFile(new,'w') as dest:
            w=ET.fromstring(z.read('xl/workbook.xml'));sheets=w.findall('{*}sheets/{*}sheet')
            i=next(n for n,v in enumerate(sheets,1) if v.get('name') in sheetnames)
            tab=f'xl/worksheets/sheet{i}.xml'
            for info in z.infolist():
                data=z.read(info)
                if info.filename==tab:
                    r=ET.fromstring(data);sd=r.find('{*}sheetData');rows=sd.findall('{*}row');source=next(x for x in rows if string(x[0])==source_id)
                    if operation=='add':
                        ext=copy.deepcopy(source);nr=max(int(x.get('r')) for x in rows)+1;ext.set('r',str(nr))
                        for c in ext:
                            if c.get('r'):c.set('r',re.sub(r'\d+$',str(nr),c.get('r')))
                        value(ext[0]).text=created_id
                        if fields:
                            cols={re.sub(r'\d+','',c.get('r')):string(c) for c in rows[0] if string(c) is not None}
                            for c in ext:
                                title=cols.get(re.sub(r'\d+','',c.get('r')))
                                if title in fields:value(c).text=fields[title]
                        sd.append(ext)
                        dim=r.find('{*}dimension')
                        if dim is not None:dim.set('ref',re.sub(r'\d+$',str(nr),dim.get('ref')))
                    else:
                        old=next(x for x in rows if string(x[0])==created_id);sd.remove(old)
                    data=ET.tostring(r,encoding='utf-8',xml_declaration=True)
                dest.writestr(info,data)
        path.write_bytes(new.getvalue())
    def build(out):
        cmd(sys.executable,generator,'--repo',testrepo,'--out',out)
        d=json.loads((out/'data/catalog.json').read_text());es={e['id']:e for e in d['entries']}
        return d,es
    base,orig=build(t/'base')
    for f in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx'):patch(f,'add')
    git('add','MY_LIB.xlsx','MY_LIB_IEC.xlsx');git('commit','-qm','QA-only: paired catalog row addition');c1=git('rev-parse','HEAD')
    plus,p=build(t/'plus')
    assert set(p)==set(orig)|{newid} and len(orig)+1==len(p)
    assert p[newid]['cardId']==p[baseline]['cardId']==orig[baseline]['cardId'] and p[newid]['seriesId']==p[baseline]['seriesId']
    assert len(plus['cards'])==len(base['cards']) and plus['build']['commit']==c1
    assert {k:v['cardId'] for k,v in p.items() if k!=newid}=={k:v['cardId'] for k,v in orig.items()}
    for f in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx'):patch(f,'remove')
    git('add','MY_LIB.xlsx','MY_LIB_IEC.xlsx');git('commit','-qm','QA-only: paired catalog row removal');c2=git('rev-parse','HEAD')
    removed,minus=build(t/'minus')
    assert set(minus)==set(orig) and c2!=c1 and removed['build']['commit']==c2
    assert [r['id'] for r in removed['cards']]==[r['id'] for r in base['cards']]
    assert all(newid not in c['entryIds'] for c in removed['cards'])
    assert all(newid not in rec.get('entries',{}) for rec in (json.loads(x.read_text()) for x in (t/'minus/data/details').glob('*.json')))
    # A new row reusing artwork was the first test. The next local commit activates
    # a real, previously reserved footprint from this exact PcbLib, proving that
    # a new visual reference is discovered instead of relying on the old PDF.
    spare='CP2102N-A02-GQFN24_DS15_JLC';new_ic='U9000';real_ic='U0002'
    for f in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx'):patch(f,'add',('Микросхемы','IEC Integrated Circuits','IEC ICs'),real_ic,new_ic,{'Footprint Ref':spare})
    git('add','MY_LIB.xlsx','MY_LIB_IEC.xlsx');git('commit','-qm','QA-only: activate existing reserved CP2102 land pattern')
    alt,variants=build(t/'new-geometry')
    assert set(variants)==set(orig)|{new_ic}
    entry=variants[new_ic]; source_ref=entry['source']['footprint']
    assert source_ref=={'library':orig[real_ic]['source']['footprint']['library'],'ref':spare}
    assert entry['cardId']!=orig[real_ic]['cardId']
    assert alt['build']['counts']['cards']==base['build']['counts']['cards']+1
    assert alt['build']['counts']['footprints']==base['build']['counts']['footprints']+1
    assert alt['build']['counts']['symbols']==base['build']['counts']['symbols']
    geom={'activatedRealFootprint':spare,'entries':len(variants),'cards':len(alt['cards']),'footprints':alt['build']['counts']['footprints']}
    if new_art:
        # The complete verified index above discovered the added card. Inspect just
        # its changed native artwork to avoid re-rendering all the unchanged cases.
        delta=t/'changed-art';(delta/'data').mkdir(parents=True)
        picked=[c for c in alt['cards'] if c['id']==entry['cardId']];assert len(picked)==1
        (delta/'data/catalog.json').write_text(json.dumps({**alt,'entries':[entry],'cards':picked}))
        cmd(sys.executable,generator.parent/'build_graphics.py','--repo',testrepo,'--out',delta,'--no-cache','--jobs','1')
        cmd(sys.executable,generator.parent/'build_models.py','--repo',testrepo,'--out',delta,'--cache',t/'empty-model-cache')
        graphic=json.loads((delta/'data/graphics.json').read_text()); models=json.loads((delta/'data/models.json').read_text())
        fid=picked[0]['footprintId']; assert set(graphic['footprints'])==set(models['footprints'])=={fid}
        fp=graphic['footprints'][fid];m=models['footprints'][fid];assert fp['ref']==m['ref']==spare and fp['padCount']>=24 and len(graphic['symbols'])==2
        assert (delta/fp['svg']).is_file() and (delta/fp['preview']).is_file() and m['representation']=='step' and m['previewStatus']=='ready'
        from PIL import Image
        with Image.open(delta/m['preview']) as posterior:posterior.load(); assert posterior.size==(592,400)
        assert m['previewMeta']['stepCount']==1 and m['previewMeta']['triangles']>0
        geom['freshNativeArtwork']={'checkedFootprintRef':m['ref'],'physicalPads':fp['padCount'],'standardSymbols':2,'stepBodies':m['previewMeta']['stepCount'],'webGLTriangles':m['previewMeta']['triangles'],'previewPx':[592,400],'cacheReused':False}
    return {'newGeometryLocalCommit':geom,'verification':'local Git commit-to-index add/remove replay','baseEntries':len(orig),'addedEntries':len(p),'removedEntries':len(minus),'baseCards':len(base['cards']),'addedCards':len(plus['cards']),'stableExistingCardIds':len(orig),'inputs':'3 throwaway commits, no external request or push; real component source and artwork unchanged','pass':True}
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--repo',required=True,type=Path);a.add_argument('--scratch',required=True,type=Path);a.add_argument('--new-art',action='store_true',help='Also render changed real footprint, both UGO and fresh STEP poster');x=a.parse_args();print(json.dumps(replay(x.repo.resolve(),x.scratch.resolve(),x.new_art),ensure_ascii=False,indent=2))
