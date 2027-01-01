#!/usr/bin/env python3
"""Build native vector symbols and registered footprint films from the current catalog."""
from __future__ import annotations
import argparse
import time
from collections import defaultdict, Counter
import hashlib
import importlib.metadata
import json
from pathlib import Path
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed

from schema import asset_id,canonical_library

def compact_json_write(path,obj):
    data=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as t:
        t.write(data);tmp=t.name
    Path(tmp).chmod(0o644);Path(tmp).replace(path)

def collect(catalog):
    units=defaultdict(set)
    cards={c['id']:c for c in catalog['cards']}
    for row in catalog['entries']:
        for name,kind,field in [('eskd','symbol','eskdSymbolId'),('iec','symbol','iecSymbolId'),('footprint','footprint','footprintId')]:
            source=row['source'][name];lib=canonical_library(source['library'],kind);ref=source['ref']
            aid=asset_id(lib,ref,kind)
            if aid!=cards[row['cardId']][field]:raise ValueError(f'Catalog identity mismatch for {row["id"]} / {name}')
            units[kind,lib].add((ref,aid))
    return units

def render_library(job):
    kind,lib_path,names,repo,out,cache_dir,signature=job
    from graphics import asset_cache
    lib_file=(repo/lib_path).resolve()
    if not lib_file.is_relative_to(repo):raise ValueError(f'Source outside repository: {lib_path}')
    def library_unavailable(message, hash_value):
        records={aid:{'library':lib_path,'ref':ref,'status':'unsupported','reason':message,
                      **({'views':[]} if kind=='symbol' else {'layers':[]})} for ref,aid in names}
        print(f'UNSUPPORTED {kind} {lib_path}: {message}',flush=True)
        return kind,lib_path,hash_value,records,False
    if not lib_file.is_file():return library_unavailable('Source library file is absent from checkout',None)
    checksum=asset_cache.file_digest(lib_file)
    base=f'assets/{kind}s';dest=out/base;dest.mkdir(parents=True,exist_ok=True)
    key=asset_cache.cache_key(signature,kind,lib_path,checksum,names)
    if cache_dir is not None:
        entry=cache_dir/key; rows=asset_cache.read(entry,key,kind,lib_path,names,dest)
        if rows is not None:
            print(f'cache hit {kind} {lib_path}: {len(rows)}',flush=True)
            return kind,lib_path,checksum,rows,True
    try:
        if kind=='symbol':
            from altium_monkey import AltiumSchLib
            from graphics.symbols import configure_fonts,render_symbol
            configure_fonts();lib=AltiumSchLib(lib_file); func=render_symbol
        else:
            from altium_monkey import AltiumPcbLib
            from graphics.footprints import render_footprint
            lib=AltiumPcbLib(lib_file);func=render_footprint
    except (OSError,ValueError,TypeError) as exc:
        return library_unavailable('Native library could not be decoded: '+type(exc).__name__,checksum)
    records={};errors=0
    for ref,aid in sorted(names):
        try:record=func(lib,ref,dest,base,aid)
        except Exception as exc:
            hint=f'{type(exc).__name__}: {exc}'.replace(str(repo),'.')
            print(f'UNSUPPORTED {kind} {lib_path} {ref}: {hint}',flush=True)
            record={'status':'unsupported','reason':hint,**({'views':[]} if kind=='symbol' else {'layers':[]})}
            errors+=1
        records[aid]={'library':lib_path,'ref':ref,**record}
    print(f'{kind:9s} {lib_path}: {len(records)-errors}/{len(records)}',flush=True)
    if cache_dir is not None and not errors:
        if asset_cache.file_digest(lib_file)!=checksum:raise RuntimeError('Source library changed during rendering')
        asset_cache.write(entry,key,kind,records,dest)
    return kind,lib_path,checksum,records,False

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--jobs',type=int,default=3,help='Whole-library worker processes (default 3)')
    parser.add_argument('--cache-dir',type=Path,help='Persistent private cache; defaults to web-catalog/.cache/graphics')
    parser.add_argument('--no-cache',action='store_true',help='Disable both reading and populating the cache')
    parser.add_argument('--stats',type=Path,help='Optional external (not site) path for timed work/cache evidence')
    start=time.monotonic()
    args=parser.parse_args();repo=args.repo.resolve();out=args.out.resolve()
    catalog=json.loads((out/'data/catalog.json').read_text(encoding='utf-8')); sources=collect(catalog)
    from graphics.symbols import configure_fonts
    matrix=configure_fonts()
    cache_dir=None if args.no_cache else (args.cache_dir or Path(__file__).resolve().parents[1]/'.cache'/'graphics').resolve()
    if cache_dir and (cache_dir==out or cache_dir.is_relative_to(out)): parser.error('Cache must be outside published output')
    from graphics import asset_cache
    signature=asset_cache.runtime_signature() if cache_dir is not None else 'no-cache'
    stats={'cacheEnabled':cache_dir is not None,'hitLibraries':[],'renderedLibraries':[]}
    result={'schemaVersion':1,'sourceCommit':catalog['build']['commit'],'renderer':{
        'name':'AltiumMonkey','version':importlib.metadata.version('altium-monkey'),
        'fonts':matrix,'placements':'Native SchLib geometry; source font sizes; presentation-only exceptions noted per view.',
        'footprints':'Native positive copper, mask openings, paste and drill geometry. Rule-mode expansion is 0 in a standalone PcbLib; project design rules are not applied. Dimensions cover drawing extents, not a component body.'},
        'sourceHashes':{},'symbols':{},'footprints':{}}
    def add(res):
        kind,path,h,rows,hit=res;result[kind+'s'].update(rows);result['sourceHashes'][path]=h
        stats['hitLibraries' if hit else 'renderedLibraries'].append(path)
    jobs=[(kind,lib,refs,repo,out,cache_dir,signature) for (kind,lib),refs in sorted(sources.items(),
              key=lambda it:-len(it[1]))]
    if args.jobs==1:
        for j in jobs:add(render_library(j))
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            futs=[pool.submit(render_library,j) for j in jobs]
            for f in as_completed(futs):add(f.result())
    result['counts']={'symbols':dict(Counter(v['status'] for v in result['symbols'].values())),
        'footprints':dict(Counter(v['status'] for v in result['footprints'].values())),
        'symbolViews':sum(len(v['views']) for v in result['symbols'].values()),
        'pads':sum(v.get('padCount',0) for v in result['footprints'].values()),
        'nativePadRecords':sum(v.get('nativePadRecords',0) for v in result['footprints'].values()),
        'conductivePads':sum(v.get('conductivePadCount',0) for v in result['footprints'].values()),
        'holes':sum(v.get('holeCount',0) for v in result['footprints'].values())}
    compact_json_write(out/'data/graphics.json',result)
    print(json.dumps(result['counts']),flush=True)
    stats['hitLibraries'].sort();stats['renderedLibraries'].sort();stats['elapsedSeconds']=round(time.monotonic()-start,3)
    print(f"Graphics cache: {len(stats['hitLibraries'])}/{len(jobs)} library hits, {len(stats['renderedLibraries'])} rendered, {stats['elapsedSeconds']}s.",flush=True)
    if args.stats:
        args.stats.parent.mkdir(parents=True,exist_ok=True)
        compact_json_write(args.stats,stats)
    if any(v['status']!='ready' for kind in ('symbols','footprints') for v in result[kind].values()):
        # Manifest is still usable: accurately states unsupported references.
        raise SystemExit(2)
if __name__=='__main__':main()
