#!/usr/bin/env python3
"""Catalog input stage, normal Python with openpyxl."""
import argparse, pathlib, hashlib, json, openpyxl
p=argparse.ArgumentParser();p.add_argument('repository');p.add_argument('output');a=p.parse_args()
root=pathlib.Path(a.repository).resolve();out=pathlib.Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
books={};active={}
for file in ('MY_LIB.xlsx','MY_LIB_IEC.xlsx'):
 w=openpyxl.load_workbook(root/file,read_only=True,data_only=True);ids={}
 for sheet in w:
  it=sheet.values;h=next(it)
  for row in it:
   d=dict(zip(h,row));id=d.get('ID')
   if not id:continue
   if id in ids:raise RuntimeError('Duplicate ID '+id)
   path=(d.get('Footprint Path') or '').replace('\\','/');name=d.get('Footprint Ref')
   if not path or not name:raise RuntimeError(f'{file}/{id} missing footprint path/ref')
   fp=(root/path).resolve()
   if not fp.is_relative_to(root) or not fp.is_file():raise RuntimeError(f'{file}/{id} invalid path {path}')
   ids[id]=(path,name)
   if file=='MY_LIB.xlsx':active.setdefault((path,name),[]).append(id)
 books[file]=ids
if books['MY_LIB.xlsx']!=books['MY_LIB_IEC.xlsx']:raise RuntimeError('Catalog footprint cross-map disagreement')
paths=sorted(root.joinpath('Footprints').rglob('*.PcbLib'))
data={'source':str(root),'sha256':{str(x.relative_to(root)):hashlib.sha256(x.read_bytes()).hexdigest() for x in paths+[root/x for x in books]},'active':[{'lib':k[0],'name':k[1],'ids':v} for k,v in sorted(active.items())], 'files':len(paths),'ids_per_book':{k:len(v) for k,v in books.items()}}
(out/'source.json').write_text(json.dumps(data,ensure_ascii=False,indent=2));print(f'{len(paths)} libraries, {len(active)} active distinct refs, {len(ids)} IDs/book')
