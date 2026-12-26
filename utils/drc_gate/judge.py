#!/usr/bin/env python3
"""Baseline-based regression gate. No raw suppression. Active exceptions narrowly typed."""
import argparse,collections,csv,hashlib,json,pathlib,re,sys,gzip
Q=pathlib.Path(__file__).parent
A=argparse.ArgumentParser();A.add_argument('results');A.add_argument('baseline');A.add_argument('--record',action='store_true');A.add_argument('--report',default=None);a=A.parse_args()
root=pathlib.Path(a.results);baseline=pathlib.Path(a.baseline);report=pathlib.Path(a.report or root/'gate_report.json')
def load(p):return json.loads(gzip.open(p,"rt",encoding="utf-8").read()) if p.suffix==".gz" else json.loads(p.read_text())
def h(s):return hashlib.sha256(json.dumps(s,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
scope_names=['active_2L','active_4L','unused_2L','unused_4L']
known_ann={'USB4085-GF-A_GCT','USB4920-00-A_GCT','USB4720-03-A_GCT'}
known_hole={'USB4105-GF-A_GCT','USB4106-GF-A_GCT','USB4110-GF-A_GCT','USB4800-03-A_GCT'}
known_npth={'USB4120-03-C_GCT','USB4145-03-0170-C_GCT','USB4220-03-0880-C_GCT','USB4235-03-C_GCT','AMASS_XT60PT_M','AMASS_XT60PT_F'}
known_ratio={'USB4120-03-C_GCT','USB4145-03-0170-C_GCT','USB4235-03-C_GCT'}
cp='CP2102N-A02-GQFN24_DS15';nt='NetTie_2_Top_1x0.5mm';tp={'TestPoint_Pad_D1.0mm','TestPoint_Pad_D1.5mm','TestPoint_Pad_D2.0mm'}
def is_gct(lib):return lib=='Footprints/MY_LIB_Connectors_GCT.PcbLib' or lib=='Footprints/GCT_USB4110-GF-A/USB4110-GF-A.PcbLib'
def classify(scope,channel,v):
 if scope.startswith('unused'):
  if scope=='unused_2L' and channel=='raw' and v['type']=='annular_width' and len(v['key'])==1 and v['key'][0][0]=='Footprints/MY_LIB_Connectors_GCT.PcbLib' and v['key'][0][1] in {'USB4085-GF-A_GCT_JLC_4L','USB4920-00-A_GCT_JLC_4L'} and 'actual 0.1500 mm' in v['description']:
   return 'reserved-4L-only-known-2L-exception'
  return 'reserved-not-release'
 if channel=='raw':
  ks=v['key'];lib,name=ks[0] if len(ks)==1 else ('','');typ=v['type'];desc=v['description'];item=' '.join(x['description'] for x in v['items'])
  if typ=='padstack' and 'negative solder paste margin' in desc:
   if ('PTH pad' in item or 'NPTH pad' in item) and any(x in lib for x in ['Connectors','CONNFLY']):return 'intentional-through-hole-no-stencil'
   if name in tp|{cp,nt}:return 'intentional-special-no-stencil'
  if typ=='padstack' and 'negative solder mask clearance' in desc and name==nt:return 'intentional-covered-nettie'
  if typ=='annular_width' and name in known_ann and is_gct(lib):return 'manufacturer-process-exception'
  if typ=='hole_clearance' and name in known_hole and is_gct(lib):return 'manufacturer-process-exception'
  if typ=='solder_mask_bridge' and name==cp and lib=='Footprints/MY_LIB_IC.PcbLib':return 'manufacturer-mask-exception'
  return 'unresolved-active'
 lib,name=v['key'];typ=v['code']
 if typ=='npth_slot_width' and name in known_npth:return 'manufacturer-process-exception'
 if typ=='pth_slot_ratio' and name in known_ratio:return 'manufacturer-process-exception'
 if typ=='mask_opening_gap' and name==cp:
  return 'manufacturer-mask-exception' if v.get('relation')=='different_net' else 'intentional-same-net-mask'
 if typ=='mask_opening_gap' and name=='ST_SOT-89' and v.get('relation')=='same_net':return 'intentional-same-net-mask'
 if typ in ('empty_paste_margin_smd','smd_no_actual_paste_aperture') and name in tp|{nt,cp}:return 'intentional-special-no-stencil'
 if typ=='smd_explicit_paste_aperture' and name==cp:return 'intentional-explicit-stencil'
 if typ=='smd_no_mask_layer' and name==nt:return 'intentional-covered-nettie'
 return 'unresolved-active'
def rounded(x):
 if isinstance(x,float):return round(x,3)
 if isinstance(x,list):return [rounded(y) for y in x]
 if isinstance(x,dict):return {k:rounded(v) for k,v in x.items()}
 return x
def canonical(channel,v,scope):
 if channel=='raw':
  typ=v['type'];desc=v['description']
  # Empirically nondeterministic witness pairs in the same RESERVED footprint.
  # Raw payload retained; exact supplemental opening-gap and text/legend geometry
  # independently compared. Compare this native witness count, not arbitrary IDs.
  if scope.startswith('unused') and typ in ('solder_mask_bridge','silk_overlap'):
   side='Front' if desc.startswith('Front') else 'Rear' if desc.startswith('Rear') else 'legend'
   return {'type':typ,'key':sorted(v['key']),'side':side,'rule':'native-witness-count'}
  # KiCad may call zero-gap overlap clearance OR shorting_items nondeterministically.
  # Preserve raw in result; gate compares the same physical pair as equivalent only at zero clearance.
  if typ=='shorting_items' or (typ=='clearance' and re.search(r'actual\s+0\.0000 mm',desc)):
   typ='zero_gap_or_short';desc='zero-gap copper conflict'
  return rounded({'type':typ,'key':sorted(v['key']),'description':desc,'items':sorted(v['items'],key=lambda x:json.dumps(x,sort_keys=True))})
 return rounded({k:x for k,x in v.items() if k not in ('ref','pos')})
signatures={};groups=collections.Counter();examples={};findings={};unresolved=[];issues=[];summaries={}
for scope in scope_names:
 d=root/scope;summary=load(d/'summary.json');summaries[scope]=summary
 if summary['coverage_errors'] or summary['screened']['footprints']!=summary['selected']:issues.append(f'{scope}: incomplete coverage')
 if sum(s['count'] for s in load(d/'shards.json')['shards'])!=summary['raw_markers']:issues.append(f'{scope}: marker shard accounting mismatch')
 if any(max(s['rule_counts'].values(),default=0)>=199 for s in load(d/'shards.json')['shards']):issues.append(f'{scope}: capped final shard')
 for channel,file in (('raw','raw.json'),('geometry','geometry.json')):
  c=collections.Counter()
  for v in load(d/file):
   status=classify(scope,channel,v);typ=v['type'] if channel=='raw' else v['code'];key=v['key'];key=key[0] if channel=='raw' and len(key)==1 else key
   lib,name=key if len(key)==2 and all(isinstance(x,str) for x in key) else ('<board>','<multiple>')
   g=(scope,channel,typ,lib,name,status);groups[g]+=1;examples.setdefault(g,v.get('description',json.dumps(v,ensure_ascii=False)))
   sig=h(canonical(channel,v,scope));c[sig]+=1;findings.setdefault(sig,{'scope':scope,'channel':channel,'type':typ,'key':[lib,name],'status':status,'evidence':canonical(channel,v,scope)})
   if status=='unresolved-active':unresolved.append({'scope':scope,'channel':channel,'finding':canonical(channel,v,scope)})
  signatures[scope+'/'+channel]=dict(c)
# Verify full inventory both layers, active+unused totals equal.
for layers in (2,4):
 x=summaries[f'active_{layers}L'];y=summaries[f'unused_{layers}L']
 if x['source_footprints']!=y['source_footprints'] or x['selected']+y['selected']!=x['source_footprints']:issues.append(f'{layers}L: active+unused coverage mismatch')
source=load(root/'source.json')
profile_sha=hashlib.sha256((Q/'profile.json').read_bytes()).hexdigest()
method_sha=hashlib.sha256((Q/'gate.py').read_bytes()+b'\0'+(Q/'judge.py').read_bytes()).hexdigest()
new=[];removed=[]
if a.record:
 if issues or unresolved:
  print('Cannot record baseline, unresolved active findings/coverage errors:',len(unresolved),issues)
 else:
  base={'profile_sha256':profile_sha,'method_sha256':method_sha,'input_sha256':source['sha256'],'source_footprints':summaries['active_2L']['source_footprints'],'signatures':signatures,'findings':findings,'note':'Known active deviations are explicitly classified; reserved findings are recorded but are not released. Baseline regression PASS is not clean DRC or fab approval.'}
  (gzip.open(baseline,"wt",encoding="utf-8").write(json.dumps(base,ensure_ascii=False)) if baseline.suffix==".gz" else baseline.write_text(json.dumps(base,ensure_ascii=False,indent=2)));print('Recorded reviewed baseline:',baseline)
else:
 base=load(baseline)
 if base['profile_sha256']!=profile_sha:issues.append('profile hash mismatch: review baseline before comparing')
 if base.get('method_sha256')!=method_sha:issues.append('method hash mismatch: rerun old source with new method before comparing')
 for k,c in signatures.items():
  b=base['signatures'].get(k,{})
  for sig,n in c.items():
   if n>b.get(sig,0): new.append({'scope_channel':k,'count_new':n-b.get(sig,0),'fingerprint':sig,**findings[sig]})
  for sig,n in b.items():
   if n>c.get(sig,0):removed.append({'scope_channel':k,'count_removed':n-c.get(sig,0),'fingerprint':sig})
status='FAIL' if issues or unresolved or new else 'PASS_NO_NEW_FINDINGS'
r={'status':status,'issues':issues,'unresolved_active':unresolved,'new_findings':new,'removed_markers':removed,'counts':{k:{'footprints':v['selected'],'pads':v['screened']['pads'],'raw':v['raw_markers'],'DRC_shards':v['shards_final'],'supplement':sum(v['supplement_categories'].values())} for k,v in summaries.items()},'profile_sha256':profile_sha,'method_sha256':method_sha,'source_hashes':source['sha256']}
report.write_text(json.dumps(r,ensure_ascii=False,indent=2))
with (report.parent/'findings_grouped.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['scope','channel','type','lib','footprint','classification','markers','example'])
 for k,n in sorted(groups.items()):w.writerow([*k,n,examples[k]])
print(status,'coverage issues',issues,'unresolved active',len(unresolved),'new markers',sum(x['count_new'] for x in new),'removed',sum(x['count_removed'] for x in removed))
sys.exit(status=='FAIL')
