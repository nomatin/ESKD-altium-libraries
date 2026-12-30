#!/usr/bin/env python3
"""Read-only SchLib electrical pin-coordinate regression gate.
Usage: python utils/validate_pin_geometry.py REPO [--cards CARDS_JSON] [--json REPORT_JSON]
Uses adjacent pin_geometry_records.py for independent CFB + compact pin parser.
Exit 1 on missing IDs, coordinate/electrical/flags differences or parse errors.
Body anchor and length differences alone are informational when hot spots match.
"""
from pathlib import Path
import argparse,collections,sys,json
from pin_geometry_records import CFB,records,prop,aux_payloads,parse_pin,find_symbol_streams

def load_lib(path):
 streams=CFB(path).streams();refs=find_symbol_streams(streams);out={}
 for ref,(prefix,data,head) in refs.items():
  pins=[parse_pin(r,i) for i,(t,r) in enumerate((t,r) for t,r in records(data) if t)]
  aux={k[len(prefix)+1:]:v for k,v in streams.items() if k.startswith(prefix+'/') and k!=prefix+'/Data'}
  wide=aux_payloads(aux.get('PinWideText',b''))
  for idx,payload in wide.items():
   p=pins[int(idx)];text=payload[4:].decode('utf-16le',errors='strict');fields=dict(v.split('=',1) for v in text.strip('\0').split('|') if '=' in v)
   p['name']=fields.get('NAME',p['name']);p['number']=fields.get('DESIGNATOR',p['number'])
  # Never silently ignore sub-unit coordinates for symbols where PinFrac exists.
  # 368dd92 contains no active matched PinFrac; require independent decoding for future versions.
  if aux_payloads(aux.get('PinFrac',b'')):
   for idx,payload in aux_payloads(aux['PinFrac']).items():pins[int(idx)]['pin_frac_payload']=payload.hex()
  out[ref]=(head,pins)
 return out

def grouped(pins,mode):
 q=collections.defaultdict(list)
 for p in pins:
  if p['mode']==mode:q[(p['part'],p['number'])].append(p)
 for L in q.values():L.sort(key=lambda p:(p['name'],p['hot'],p['orientation'],p['body'],p['length']))
 return q

def audit(repo,cards=None):
 P=Path(repo)/'Symbols';report={'source':str(repo),'counts':{},'active_card_count':len(cards) if cards else None,'active_pair_count':None if cards is None else 0,'pairs':[],'one_sided':[],'errors':[]};counts=collections.Counter();C=collections.defaultdict(list)
 for i,c in enumerate(cards or [],1):C[(c['symbol_lib'],c['symbol_ref'],c['symbol_iec_lib'],c['symbol_iec_ref'])].append(i)
 seen=set()
 if not P.is_dir():raise FileNotFoundError(P)
 for iec in sorted(P.glob('*_IEC.SchLib')):
  if not iec.with_name(iec.stem.removesuffix('_IEC')+'.SchLib').exists():report['errors'].append({'lib':iec.name,'error':'ESKD library missing'})
 for left in sorted(P.glob('*.SchLib')):
  if left.stem.endswith('_IEC'):continue
  right=left.with_name(left.stem+'_IEC.SchLib')
  if not right.exists():report['errors'].append({'lib':left.name,'error':'IEC library missing'});continue
  A=load_lib(left);B=load_lib(right);counts['ESKD_refs']+=len(A);counts['IEC_refs']+=len(B)
  for label,refs in [('ESKD',A.keys()-B.keys()),('IEC',B.keys()-A.keys())]:
   for ref in sorted(refs):
    report['one_sided'].append({'lib':left.name if label=='ESKD' else right.name,'ref':ref,'edition':label});counts[label+'_only']+=1
    if label=='IEC':report['errors'].append({'lib':right.name,'ref':ref,'error':'ESKD counterpart missing'})
  for ref in sorted(A.keys()&B.keys()):
   key=(left.name,ref,right.name,ref);seen.add(key);ha,pa=A[ref];hb,pb=B[ref];entry={'libraries':key,'cards':C.get(key,[]),'part_count_headers':[ha.get('PartCount'),hb.get('PartCount')],'display_mode_headers':[ha.get('DisplayModeCount'),hb.get('DisplayModeCount')],'mode_mappings':[],'critical':[],'body_length_differences':[]};counts['pairs']+=1
   if key in C:counts['active_pairs']+=1
   if ha.get('PartCount')!=hb.get('PartCount'):entry['critical'].append({'field':'PartCount','ESKD':ha.get('PartCount'),'IEC':hb.get('PartCount')})
   ma={p['mode'] for p in pa};mb={p['mode'] for p in pb};
   if 0 not in ma or 0 not in mb:entry['critical'].append({'field':'missing_primary_pin_mode','ESKD':sorted(ma),'IEC':sorted(mb)})
   mappings=sorted({(mode,mode if mode in mb else 0) for mode in ma}|{(mode if mode in ma else 0,mode) for mode in mb})
   for am,bm in mappings:
    G,H=grouped(pa,am),grouped(pb,bm);label='primary' if am==bm==0 else 'extra_mode';counts[label+'_mappings']+=1;match=0
    for pkey in sorted(G.keys()|H.keys()):
     g,h=G.get(pkey,[]),H.get(pkey,[])
     if len(g)!=len(h):entry['critical'].append({'modes':[am,bm],'pin':pkey,'field':'multiplicity','ESKD':len(g),'IEC':len(h)});counts['unmatched_records']+=abs(len(g)-len(h))
     for u,v in zip(g,h):
      match+=1;counts[label+'_matched_records']+=1
      for f in ('hot','orientation','number','name','electrical','formal_type','flags','symbols'):
       if u[f]!=v[f]:entry['critical'].append({'modes':[am,bm],'pin':pkey,'field':f,'ESKD':u[f],'IEC':v[f]})
      if 'pin_frac_payload' in u or 'pin_frac_payload' in v:
       entry['critical'].append({'modes':[am,bm],'pin':pkey,'field':'PinFrac requires independent sub-unit decoding','ESKD':u.get('pin_frac_payload'),'IEC':v.get('pin_frac_payload')})
      if (u['body'],u['length'])!=(v['body'],v['length']):entry['body_length_differences'].append({'modes':[am,bm],'pin':pkey,'ESKD':{k:u[k] for k in ('body','length','hot')},'IEC':{k:v[k] for k in ('body','length','hot')}})
    entry['mode_mappings'].append({'ESKD_mode':am,'IEC_mode':bm,'matched_pin_records':match})
   counts['different_body_length_records']+=len(entry['body_length_differences']);counts['critical_differences']+=len(entry['critical']);counts['critical_pairs']+=bool(entry['critical']);report['pairs'].append(entry)
 if C:
  report['active_pairs_missing']=[{'pair':p,'cards':C[p]} for p in C.keys()-seen];counts['active_missing']+=len(report['active_pairs_missing'])
  report['active_pair_count']=counts['active_pairs']
 if not counts['pairs']:report['errors'].append({'error':'no matched symbols'})
 report['counts']=dict(counts);report['pass']=not any((report['errors'],counts['critical_differences'],counts['active_missing'],counts['unmatched_records']));return report

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('repo');p.add_argument('--cards');p.add_argument('--json');a=p.parse_args();cards=json.loads(Path(a.cards).read_text()) if a.cards else None
 r=audit(a.repo,cards);print(json.dumps({'pass':r['pass'],'counts':r['counts'],'body_length_differences':[p for p in r['pairs'] if p['body_length_differences']],'critical_pairs':[p for p in r['pairs'] if p['critical']],'errors':r['errors']},ensure_ascii=False,indent=2));
 if a.json:Path(a.json).write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
 return 0 if r['pass'] else 1
if __name__=='__main__':raise SystemExit(main())
