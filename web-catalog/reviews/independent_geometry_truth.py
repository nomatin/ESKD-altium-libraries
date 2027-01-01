#!/usr/bin/env python3
"""Read-only KiCad cross-reader oracle for active Altium footprints and STEP payload identity.
Run with system Python containing pcbnew 10, never ngspice/Altium. Output is test
data kept outside the published site; it contains no geometry payload or local paths."""
import argparse, hashlib, json, os, re, sys, tempfile, zlib
from collections import Counter, defaultdict
from pathlib import Path
from struct import unpack_from
def files_by_embedded_name(repo, lib):
    # This utility only decodes Compound File Binary directory streams; no website code.
    sys.path.insert(0,str(repo/'utils'))
    from pin_geometry_records import CFB
    streams=CFB(repo/lib).streams()
    raw=streams.get('/Library/Models/Data',b'')
    p=0;number=0;by_name=defaultdict(set)
    while p+4<=len(raw):
        n=unpack_from('<I',raw,p)[0];p+=4
        if n>len(raw)-p:raise ValueError(f'Corrupt model entry in {lib}')
        props={}
        for frag in raw[p:p+n].rstrip(b'\x00').split(b'|'):
            if b'=' in frag:
                a,b=frag.split(b'=',1);props[a]=b
        p+=n
        stream=streams.get('/Library/Models/'+str(number))
        if stream and props.get(b'NAME'):
            content=zlib.decompress(stream)
            if b'ISO-10303-21;' in content[:512]:
                by_name[props[b'NAME'].decode('cp1252')].add(hashlib.sha256(content).hexdigest())
        number+=1
    return by_name
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--repo',type=Path,required=True);parser.add_argument('--site',type=Path,required=True);parser.add_argument('--json',type=Path,required=True);args=parser.parse_args()
    base=json.loads((args.site/'data/catalog.json').read_text())
    root=args.repo.resolve();targets=defaultdict(dict)
    for e in base['entries']:
        f=e['source']['footprint']; key=hashlib.sha256((f['library']+'\n'+f['ref']).encode()).hexdigest()[:16]
        targets[f['library']][f['ref']]='f-'+key
    with tempfile.TemporaryDirectory(prefix='catalog-kicad-oracle-') as tmp:
        for i in ('XDG_CACHE_HOME','XDG_CONFIG_HOME','XDG_DATA_HOME'):
            os.environ[i]=str(Path(tmp)/i);Path(os.environ[i]).mkdir()
        import pcbnew as p
        plug=p.PCB_IO_MGR.FindPlugin(p.PCB_IO_MGR.ALTIUM_DESIGNER)
        data={}
        xyz=lambda v:[round(getattr(v,a),8) for a in ('x','y','z')]
        for lib,refs in sorted(targets.items()):
            by_name=files_by_embedded_name(root,lib)
            for ref,fid in refs.items():
                fp=plug.FootprintLoad(str(root/lib),ref)
                if fp is None:raise ValueError(f'{lib} / {ref} could not import')
                pads=[]; models=[]
                for v in fp.Pads():
                    offset=v.GetPosition()-fp.GetPosition()
                    pads.append({'number':v.GetNumber(),'xy':[p.ToMM(offset.x),p.ToMM(offset.y)],'size':[p.ToMM(v.GetSize().x),p.ToMM(v.GetSize().y)],'drill':[p.ToMM(v.GetDrillSize().x),p.ToMM(v.GetDrillSize().y)],'npth':v.GetAttribute()==p.PAD_ATTRIB_NPTH})
                for v in fp.Models():
                    name=v.m_Filename.removeprefix('kicad-embed://')
                    models.append({'name':name,'sha256':sorted(by_name.get(name,set())),'offsetMm':xyz(v.m_Offset),'rotationDeg':xyz(v.m_Rotation),'scale':xyz(v.m_Scale)})
                data[fid]={'ref':ref,'lib':lib,'pads':pads,'models':models}
            print(f'{lib}: {len(refs)}',flush=True)
        args.json.write_text(json.dumps({'kiCad':p.GetBuildVersion(),'commit':base['build']['commit'],'footprints':data},ensure_ascii=False))
        print(f'{len(data)} active FP, {sum(len(f["pads"]) for f in data.values())} imported pads; {sum(bool(v["models"]) for v in data.values())} with associated model(s).')
if __name__=='__main__':main()
