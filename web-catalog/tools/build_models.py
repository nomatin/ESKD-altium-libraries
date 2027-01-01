#!/usr/bin/env python3
"""Extract exact native models. No CAD uploads, network requests or repository changes.

STEP is deduplicated by uncompressed SHA-256. The static server carries a gzip
mirror for offline staging. Only byte-identical tracked source files receive
a commit-pinned raw GitHub URL. The separate asset-store mapping is explicit.
"""
from __future__ import annotations
import argparse, collections, gzip, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zlib, uuid
from pathlib import Path
from urllib.parse import quote
from altium_monkey.altium_pcblib import AltiumPcbLib
from schema import asset_id

HERE=Path(__file__).resolve().parents[1]
MM_PER_UNIT=.00000254  # Altium 1/10000 mil, converted to mm

def dump(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8')
def tracked_steps(root,commit):
    files=subprocess.check_output(['git','-C',str(root),'ls-tree','-r','--name-only','-z',commit]).decode().split('\0')
    files=sorted((n for n in files if Path(n).suffix.lower() in ('.step','.stp')), key=lambda n:(not n.startswith('3D/'),len(n),n))
    result={}
    for n in files:
        # Hash exact immutable git blob, not a local untracked candidate.
        blob=subprocess.check_output(['git','-C',str(root),'show',commit+':'+n])
        result.setdefault(hashlib.sha256(blob).hexdigest(),n)
    return result
def rgb(color): return '#%02x%02x%02x'%(color&255,(color>>8)&255,(color>>16)&255)
def scalar(x): return round(float(x)*MM_PER_UNIT,7)
def native_extrusion(body,bodyi):
    if any(v._is_round_raw for v in body.outline): return None
    if len(body.outline)<3 or body.model_extruded_max_z <= body.model_extruded_min_z: return None
    def points(verts):
        ps=[[scalar(v.x),scalar(v.y)] for v in verts]
        return ps[:-1] if ps and ps[-1]==ps[0] else ps
    return {'bodyIndex':bodyi,'type':'altium-extrusion','outline':points(body.outline),'holes':[points(h) for h in body.holes],
            'bottomMm':scalar(body.model_extruded_min_z),'topMm':scalar(body.model_extruded_max_z),'color':rgb(body.body_color_3d),'opacity':round(body.body_opacity_3d,3)}
def cachekey(*parts):
    h=hashlib.sha256()
    for part in parts: h.update(part);h.update(b'\x00')
    return h.hexdigest()
def collect(root,out,cache,kicad_python):
    cat=json.loads((out/'data/catalog.json').read_text()); commit=cat['build']['commit']; owner=cat['build']['repository']
    if not re.fullmatch('[a-f0-9]{40}',commit) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',owner):raise ValueError('Invalid source commit/repository')
    refs={}; bylib=collections.defaultdict(dict)
    for e in cat['entries']:
        f=e['source']['footprint'];fid=asset_id(f['library'],f['ref'],'footprint');refs[fid]=f;bylib[f['library']][f['ref']]=fid
    standalone=tracked_steps(root,commit)
    # Cache only native and derived read-only output, outside dist. Old commits cannot
    # collide: even same ref/filenames require same library bytes + import version.
    cache.mkdir(parents=True,exist_ok=True);libhash={l:hashlib.sha256((root/l).read_bytes()).digest() for l in bylib}
    with tempfile.TemporaryDirectory(prefix='catalog-kicad-') as tmp:
        tmp=Path(tmp); env={**os.environ,'XDG_CONFIG_HOME':str(tmp/'config'),'XDG_DATA_HOME':str(tmp/'data'),'XDG_CACHE_HOME':str(tmp/'cache'),'HOME':str(tmp)}
        version=subprocess.check_output([kicad_python,'-c','import pcbnew;print(pcbnew.GetBuildVersion())'],env=env,text=True).strip()
        bkey=cachekey((HERE/'tools/model_board.py').read_bytes(), json.dumps(refs,sort_keys=True).encode(),version.encode(),*(libhash[l] for l in sorted(bylib)))
        boardcache=cache/'boards'/bkey
        def good_board_cache(base):
            try:
                ix=json.loads((base/'index.json').read_bytes())
                if set(ix)!=set(refs):return False
                for fid,item in ix.items():
                    raw=gzip.decompress((base/'geometry'/(fid+'.json.gz')).read_bytes());meta=item['board']
                    if len(raw)!=meta['byteLength'] or hashlib.sha256(raw).hexdigest()!=meta['sha256']:return False
                return True
            except (OSError,zlib.error,EOFError,ValueError,TypeError,KeyError):return False
        if not good_board_cache(boardcache):
            boardcache.parent.mkdir(parents=True,exist_ok=True)
            if boardcache.exists():boardcache.rename(boardcache.with_name(bkey+'.invalid-'+uuid.uuid4().hex))
            with tempfile.TemporaryDirectory(prefix='.board-build-',dir=boardcache.parent) as stage_dir:
                tc=Path(stage_dir)/'output';tc.mkdir();dump(tmp/'refs.json',refs)
                subprocess.run([kicad_python,str(HERE/'tools/model_board.py'),str(root),str(tc/'geometry'),str(tmp/'refs.json'),str(tc/'index.json')],env=env,check=True)
                if not good_board_cache(tc):raise ValueError('Native PCB reader produced incomplete/invalid board assets')
                try:tc.rename(boardcache)
                except OSError:
                    if not good_board_cache(boardcache):raise
        placements=json.loads((boardcache/'index.json').read_text());shutil.copytree(boardcache/'geometry',out/'assets/boards',dirs_exist_ok=True)
    storage=out/'assets/models';storage.mkdir(parents=True,exist_ok=True);saved={};footprints={}
    for lib,footrefs in sorted(bylib.items()):
        parsed=AltiumPcbLib.from_file(root/lib)
        modelindex={m.id.upper():(i,m,compressed) for i,(m,compressed) in enumerate(parsed.get_embedded_model_entries())}
        shapes={fp.name:fp for fp in parsed.footprints}
        for ref,fid in sorted(footrefs.items()):
            fp=shapes[ref]; by_kicad=placements[fid]['placements']; source_models=[];native=[];unresolved=[]
            for bodyi,b in enumerate(fp.component_bodies):
                if b.model_type==0:  # Altium native extruded region, NOT vendor STEP.
                    vol=native_extrusion(b,bodyi)
                    if vol:native.append(vol)
                    else: unresolved.append(f'Неподдерживаемая геометрия объёмного тела {bodyi+1}')
                    continue
                pair=modelindex.get(b.model_id.upper())
                if b.model_type!=1 or not pair:
                    unresolved.append(f'Не удалось разрешить родную модель {bodyi+1} ({b.model_name})');continue
                idx,m,compressed=pair;raw=zlib.decompress(compressed)
                if not raw.lstrip().startswith(b'ISO-10303-21;'):raise ValueError(f'Unsupported non-STEP payload: {lib}/{ref}/{m.name}')
                digest=hashlib.sha256(raw).hexdigest(); fname=Path(m.name.replace('\\','/')).name
                matches=[x for x in by_kicad if x['file'].replace('\\','/').rsplit('/',1)[-1].casefold()==fname.casefold()]
                if len(matches)==1:k=matches[0]
                elif len(by_kicad)==1 and sum(bb.model_type==1 for bb in fp.component_bodies)==1:
                    k=by_kicad[0]  # KiCad normalizes certain STEP names to its generated .step suffix
                    # Prevent arbitrary matches: original name/stem must agree.
                    if Path(k['file'].rsplit('/',1)[-1]).stem.casefold()!=Path(fname).stem.casefold():raise ValueError(f'GUID/name mismatch in {ref}: {fname} != {k["file"]}')
                else:raise ValueError(f'Ambiguous KiCad body placement for {lib}/{ref}: {fname} / {by_kicad}')
                rel=f'assets/models/{digest}.step.gz'
                if digest not in saved:
                    bodycache=cache/'steps'/(digest+'.step.gz');bodycache.parent.mkdir(parents=True,exist_ok=True)
                    try: cache_ok=bodycache.is_file() and hashlib.sha256(gzip.decompress(bodycache.read_bytes())).hexdigest()==digest
                    except (OSError,zlib.error,EOFError):cache_ok=False
                    if not cache_ok:
                        with tempfile.NamedTemporaryFile(dir=bodycache.parent,prefix='step-',delete=False) as t:
                            t.write(gzip.compress(raw,compresslevel=7,mtime=0));tempname=t.name
                        os.replace(tempname,bodycache)
                    shutil.copy2(bodycache,out/rel)
                    saved[digest]={'byteLength':len(raw),'compressedBytes':bodycache.stat().st_size}
                srcpath=standalone.get(digest)
                source={'kind':'repository-step' if srcpath else 'embedded-step','library':lib,'ref':ref,'bodyIndex':bodyi,'modelId':b.model_id,'embeddedIndex':idx,'filename':fname}
                model={'id':'m-'+digest[:20],'sha256':digest,**saved[digest],'format':'step','localUrl':rel,'source':source,
                       'transform':{'offsetMm':k['offsetMm'],'rotationDeg':[-r for r in k['rotationFileDeg']],'order':'ZYX','scale':k['scale'],'visible':k['show'],'opacity':k['opacity']}}
                if srcpath:
                    source['repositoryPath']=srcpath;model['url']=f'https://raw.githubusercontent.com/{owner}/{commit}/{quote(srcpath,safe="/")}'
                if 'nominal_proxy' in fname.lower():model['nominalProxy']=True
                source_models.append(model)
            if source_models:
                status='ready';rep='step';note='Номинальная параметрическая STEP-модель, не CAD производителя.' if any(m.get('nominalProxy') for m in source_models) else None
            elif native:status='no-model';rep='native-extrusion';note='STEP отсутствует. Показаны объёмные тела из исходного Altium PcbLib.'
            else:status='blocked' if unresolved else 'no-model';rep='bare-footprint';note='STEP и объёмные тела отсутствуют. Показано только посадочное место на демонстрационной плате.'
            rec={'library':lib,'ref':ref,'status':status,'representation':rep,'models':source_models,'board':placements[fid]['board']}
            if native:rec['nativeBodies']=native
            if rep=='bare-footprint':
                artwork=json.loads(gzip.decompress((out/rec['board']['url']).read_bytes()))
                if not any(artwork[k] for k in ('topPads','bottomPads','topSilk','bottomSilk','holes')):
                    note='Объёмного тела нет. Медь скрыта маской: в 3D видна только демонстрационная плата; медь показана во вкладке «Футпринт».'
            if note:rec['note']=note
            if unresolved:rec['reason']='; '.join(unresolved)
            if not source_models:rec.setdefault('reason',note)
            footprints[fid]=rec
    return {'schemaVersion':1,'build':{'commit':commit,'repository':owner,'placementReader':f'KiCad {version} Altium importer','dimensions':'millimeters','localSourceMode':'same-origin gzip mirror','repositorySourceMode':'immutable git blob when byte-identical; content-addressed asset otherwise','counts':{'footprints':len(footprints),'stepPlacements':sum(len(f['models']) for f in footprints.values()),'uniqueStep':len(saved),'sourceSteps':len(set(m['sha256'] for f in footprints.values() for m in f['models'] if m.get('url'))),'stepBytes':sum(v['byteLength'] for v in saved.values()),'compressedStepBytes':sum(v['compressedBytes'] for v in saved.values()),'nativeOnly':sum(f['representation']=='native-extrusion' for f in footprints.values()),'bareOnly':sum(f['representation']=='bare-footprint' for f in footprints.values())}},'footprints':dict(sorted(footprints.items()))}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,default=HERE.parent);p.add_argument('--out',type=Path,default=HERE/'dist');p.add_argument('--cache',type=Path,default=HERE/'.cache'/'3d')
    p.add_argument('--kicad-python',default=os.environ.get('KICAD_PYTHON','/usr/bin/python3'));p.add_argument('--skip-previews',action='store_true',help='Development only');p.add_argument('--skip-brep',action='store_true',help='Development only');a=p.parse_args()
    root,out,cache=a.repo.resolve(),a.out.resolve(),a.cache.resolve()
    from prepare_viewer import stage
    stage(out)
    data=collect(root,out,cache,a.kicad_python);dest=out/'data/models.json';dump(dest,data)
    if not a.skip_brep:
        subprocess.run([sys.executable,str(HERE/'tools/model_quality.py'),'--out',str(out),'--cache',str(cache)],check=True)
    if not a.skip_previews:
        subprocess.run([sys.executable,str(HERE/'tools/model_previews.py'),'--out',str(out),'--cache',str(cache)],check=True)
    print(json.dumps(data['build']['counts'],indent=2))
if __name__=='__main__': main()
