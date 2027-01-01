"""Cross-check a generated graphic manifest against an independently read KiCad
snapshot and source native pad dimensions. No source CAD writes or PCB fabrication."""
from __future__ import annotations
import argparse,collections,math,json,xml.etree.ElementTree as ET
from pathlib import Path
from altium_monkey import AltiumPcbLib

def check(repo,manifest,kicad):
    gf=json.loads(manifest.read_text())
    root=manifest.parent.parent
    geom={(v['library'],v['ref']):v for v in gf['footprints'].values()}
    snapshot=json.loads(kicad.read_text());issues=[];totals=collections.Counter();maxerr=collections.Counter();why=collections.Counter()
    bylib=collections.defaultdict(list)
    for l,r,kpads in snapshot['footprints']:bylib[l].append((r,kpads))
    for l,refs in bylib.items():
        native=AltiumPcbLib(repo/l)
        for ref,kpads in refs:
            f=native.find_footprint(ref);meta=geom[l,ref]
            fp=ET.fromstring((root/meta['svg']).read_bytes())
            labels=next((e for e in fp if e.get('data-layer')=='pad-labels'),())
            display={(e.text,round(float(e.get('x'))*1000),round(float(e.get('y'))*1000)) for e in labels}
            native_pads=[p for p in f.pads if p.hole_size or p.layer_ref().family.value=='signal' or p.layer_ref().token=='MULTILAYER']
            totals['sourceNativePadRecords']+=len(f.pads);totals['nativePhysicalPads']+=len(native_pads)
            totals['kicadPhysicalPads']+=len(kpads);totals['footprints']+=1
            if len(native_pads)!=len(kpads) or meta['padCount']!=len(kpads):
                issues.append([ref,'physical pad count',len(native_pads),len(kpads),meta['padCount']]);continue
            groups=collections.defaultdict(list)
            for k in kpads:
                groups['' if k[-1] else k[0]].append(k)
            for p in native_pads:
                npth=bool(p.hole_size>0 and not p.is_plated)
                label='' if npth else p.designator
                matches=groups[label]
                if not matches:issues.append([ref,p.designator,'missing KiCad number']);continue
                px,py=p.x*2.54,-p.y*2.54
                found=min(matches,key=lambda k:math.dist((px,py),k[1:3]));matches.remove(found)
                k,xx,yy,sx,sy,dx,dy,isNPTH=found
                ce=math.dist((px,py),(xx,yy))
                if ce>10000:issues.append([ref,label,'pad anchor mismatch nm',ce])
                if npth!=isNPTH:issues.append([ref,label,'NPTH disagreement'])
                maxerr['padAnchorNm']=max(maxerr['padAnchorNm'],round(ce,2))
                # KiCad normalizes the orientation of width/height for slotted holes.
                # Compare symmetric quantized dimensions independent of orientation.
                sizes=sorted((sx,sy));native_sizes=sorted((p.top_width*2.54,p.top_height*2.54))
                se=max(abs(i-j) for i,j in zip(sizes,native_sizes))
                if se>10000:why[('pad-size',round(se/1000))]+=1
                maxerr['padSizeNm']=max(maxerr['padSizeNm'],round(se,2))
                native_dr=sorted((p.hole_size*2.54,(p.slot_size if p.hole_shape==2 and p.slot_size>p.hole_size else p.hole_size)*2.54))
                de=max(abs(i-j) for i,j in zip(sorted((dx,dy)),native_dr))
                if de>10000:issues.append([ref,label,'drill diameter/length nm',de])
                maxerr['drillSizeNm']=max(maxerr['drillSizeNm'],round(de,2))
                if dx or dy:totals['kicadDrills']+=1
                if dx!=dy:totals['kicadSlots']+=1
                if isNPTH:totals['kicadNPTH']+=1
                if label:
                    pxm,pym=p.pad_center_mils()
                    m=(label,round(pxm*25.4),round(-pym*25.4))
                    if m not in display and min((math.hypot(X-m[1],Y-m[2]) for name,X,Y in display if name==label),default=100000)>1.5:
                        issues.append([ref,label,'missing source pad annotation'])
                    else:totals['verifiedAnnotations']+=1
                elif npth and any(a==p.designator and a and math.hypot(xx/1000-X,yy/1000-Y)<5 for a,X,Y in display):
                    issues.append([ref,k,'NPTH labeled as electrical'])
            if meta['holeCount']!=sum(bool(k[5] or k[6]) for k in kpads):issues.append([ref,'drill count'])
            if meta['slotCount']!=sum(k[5]!=k[6] for k in kpads):issues.append([ref,'slot count'])
            if meta['npthCount']!=sum(k[-1] for k in kpads):issues.append([ref,'NPTH count'])
    return {'sourceCommit':gf['sourceCommit'],'kicad':snapshot['kicad'],'totals':dict(totals),'maximumDifferenceNm':dict(maxerr),
            'sizeNormalizationNotes':[{'type':k[0],'differenceMicron':k[1],'count':v} for k,v in why.items()],
            'errors':issues}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--repo',type=Path,required=True);a.add_argument('--manifest',type=Path,required=True);a.add_argument('--kicad-snapshot',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    opt=a.parse_args();d=check(opt.repo,opt.manifest,opt.kicad_snapshot);opt.out.write_text(json.dumps(d,ensure_ascii=False,indent=2))
    print(d['totals'],d['maximumDifferenceNm'],f"errors {len(d['errors'])}")
    if d['errors']:raise SystemExit(2)
