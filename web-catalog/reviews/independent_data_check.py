#!/usr/bin/env python3
"""Independent full source-to-output verification. Does not import any catalog generator."""
import argparse, hashlib, json, re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit, unquote
from openpyxl import load_workbook

def load_sources(root, name):
    """Use raw cached Excel values, not the project's validator or generated manifest."""
    book = load_workbook(root / name, read_only=True, data_only=True)
    by_id = {}
    for sheet in book:
        rows = sheet.values
        headers = next(rows)
        for n, data in enumerate(rows, 2):
            fields = {k: v for k, v in zip(headers, data) if k and v is not None and v != ''}
            if 'ID' not in fields:
                continue
            assert fields['ID'] not in by_id, f'duplicate in source: {name} row {n}'
            by_id[fields['ID']] = (sheet.title, n, fields)
    book.close()
    return by_id

def field_value(key, value):
    if (key in {'Library Path','Footprint Path','Sim File','Datasheet','HelpURL'}
            or re.fullmatch(r'ComponentLink\d+URL', key)):
        if not isinstance(value, str) or re.match(r'^https?://', value, re.I):
            return value
        pcs = value.replace('\\','/').split('/')
        match = [i for i,p in enumerate(pcs) if p in {'Datasheets','Simulation','Footprints','Symbols'}]
        if match:
            return '/'.join(pcs[match[-1]:])
    return value

def source_id(library, ref, prefix):
    return prefix+'-'+hashlib.sha256((library+'\n'+ref).encode()).hexdigest()[:16]

def verify(repo, dist):
    load=lambda path: json.loads(path.read_text(encoding='utf-8'))
    base=load(dist/'data/catalog.json')
    left,right=load_sources(repo,'MY_LIB.xlsx'),load_sources(repo,'MY_LIB_IEC.xlsx')
    findings, tally=[], Counter()
    def check(test, note):
        if not test: findings.append(note)
    def unique(rows):
        ids=[r['id'] for r in rows]
        check(len(ids)==len(set(ids)), 'duplicate ids in manifest')
        return {r['id']:r for r in rows}
    entries, cards, categories=map(unique,(base['entries'],base['cards'],base['categories']))
    check(set(entries)==set(left)==set(right),'ID set differs from raw sources')
    field_mismatches = defaultdict(lambda: [0,[]])
    combos=defaultdict(set); expected_fp=set();expected_symbols=set()
    covered=set()
    offsets={}
    for path in sorted((dist/'data/details').glob('*.json')):
        shard=load(path)
        check(shard.get('commit')==base['build']['commit'], f'stale detail revision: {path.name}')
        check(not set(shard['entries']).intersection(covered), f'duplicate entries between shards: {path.name}')
        covered.update(shard['entries'])
        for key,value in shard['entries'].items():
            offsets[key]=(path.relative_to(dist).as_posix(), value)
    check(covered==set(entries),'all source IDs must have individual detail')
    for ident,(sheet,rowno,es) in left.items():
        othersheet,rowno_iec,ie=right[ident]
        e=entries[ident]; c=cards[e['cardId']]
        paths=[field_value(k,d[k]) for k,d in [('Library Path',es),('Library Path',ie),('Footprint Path',es)]]
        refs=[es['Library Ref'],ie['Library Ref'],es['Footprint Ref']]
        s,t,f=[source_id(p,r,flag) for p,r,flag in zip(paths,refs,'ssf')]
        expected_symbols.update((s,t));expected_fp.add(f); combos[s,t,f].add(ident)
        check(all((repo/p).is_file() for p in paths),f'bad source library for {ident}')
        check((c['eskdSymbolId'],c['iecSymbolId'],c['footprintId'])==(s,t,f),f'incorrect card links for {ident}')
        for attr,path,ref in zip(('eskd','iec','footprint'),paths,refs):
            v=e['source'][attr]
            check((v.get('library'),v.get('ref'))==(path,ref),f'entry source drift {ident}.{attr}')
        check(categories[e['categoryId']]['name']==sheet,f'category changed for {ident}')
        series={item['id'] for item in categories[e['categoryId']]['series']}
        check(e['seriesId'] in series,f'parent series missing {ident}')
        shard, det=offsets.get(ident,(None,{}))
        check(shard==e['detailsUrl'],f'shard mismatch {ident}')
        check(det.get('row')=={'eskd': rowno,'iec':rowno_iec},f'wrong original row {ident}')
        a=det.get('parameters',{});b=dict(a)
        for k,v in det.get('iecOverrides',{}).items():
            if v is None:b.pop(k,None)
            else:b[k]=v
        for standard,raw,render in [('eskd',es,a),('iec',ie,b)]:
            for k in set(raw) | set(render):
                tally['checkedFields']+=1
                exp=field_value(k,raw.get(k));actual=render.get(k)
                if (exp!=actual) or ((k in raw)!=(k in render)):
                    compact=field_mismatches[(standard,k)]
                    compact[0]+=1
                    if len(compact[1])<3: compact[1].append(ident)
        if e['id'].startswith('TP'):check(e.get('mpn') in (None,''),f'made-up test point MPN {ident}')
        dx=e.get('datasheet') or {}
        if dx.get('path'):
            check((repo/dx['path']).is_file(),f'missing datasheet {ident}')
            check(unquote(urlsplit(dx.get('url','')).path).endswith('/'+base['build']['commit']+'/'+dx['path']),f'non-pinned or wrong datasheet link {ident}')
        if dx.get('path') or dx.get('url'):tally['datasheets']+=1
    for (standard,key),(n,ids) in field_mismatches.items():
        findings.append(f'{standard}: {key} mismatch in {n} entries; examples {ids!r}')
    check(len(cards)==len(combos),'number of distinct geometries inconsistent')
    for cid,c in cards.items():
        k=c['eskdSymbolId'],c['iecSymbolId'],c['footprintId']
        check(set(c['entryIds']) == combos[k], f'geometry group incorrect {cid}')
        check(len(c['entryIds'])==len(set(c['entryIds'])) and c['representativeId'] in c['entryIds'], f'geometry members invalid {cid}')
        check(set(c['seriesIds'])=={entries[i]['seriesId'] for i in c['entryIds']},f'multiseries membership lost {cid}')
    expected_counts={'entries':len(left),'categories':len({s for s,n,d in left.values()}),'symbols':len(expected_symbols),'footprints':len(expected_fp),'cards':len(combos)}
    for k,n in expected_counts.items():check(n==base['build']['counts'].get(k),f'wrong build count {k}')
    for cat in categories.values():
        members=[e for e in entries.values() if e['categoryId']==cat['id']]
        check((len(members),len({e['cardId'] for e in members}))==(cat['count'],cat['cardCount']), f'category count {cat["name"]}')
        for s in cat['series']:
            subset=[e for e in members if e['seriesId']==s['id']]
            check((len(subset),len({e['cardId'] for e in subset}))==(s['count'],s['cardCount']),f'series count {s["name"]}')
    forbidden=re.compile(rb'(?i)\b[A-Z]:(?:\\\\|/)(?:users|windows|temp|program[ ]files)|file:/{1,3}|/(?:home|workspace/|private/var)/?')
    for fn in (dist/'data').rglob('*.json'):
        if forbidden.search(fn.read_bytes()): findings.append(f'private file path in {fn.relative_to(dist)}')
    return {'verification':'independent source-to-site','revision':base['build']['commit'],'inputs':expected_counts,'fieldComparisons':tally['checkedFields'],'bookedDatasheets':tally['datasheets'],'failures':findings}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    res=verify(args.repo,args.out);print(json.dumps(res,ensure_ascii=False,indent=2));raise SystemExit(1 if res['failures'] else 0)
