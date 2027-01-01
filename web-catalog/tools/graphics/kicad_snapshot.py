"""Independent read-only KiCad importer evidence. Run with system Python, pcbnew 10."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import pcbnew

def snap(repo,out,manifest):
    catalog=json.loads(manifest.read_text())
    refs=sorted({(e['source']['footprint']['library'],e['source']['footprint']['ref']) for e in catalog['entries']})
    kicad=pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.ALTIUM_DESIGNER)
    rows=[]
    for lib,ref in refs:
        f=kicad.FootprintLoad(str(repo/lib),ref)
        if f is None:raise ValueError((lib,ref))
        raw=[]
        for p in f.Pads():
            pos=p.GetPosition(); dr=p.GetDrillSize(); size=p.GetSize()
            raw.append([p.GetNumber(),pos.x,pos.y,size.x,size.y,dr.x,dr.y,p.GetAttribute()==pcbnew.PAD_ATTRIB_NPTH])
        rows.append([lib,ref,raw])
    out.write_text(json.dumps({'kicad':pcbnew.GetBuildVersion(),'footprints':rows},ensure_ascii=False,separators=(',',':')))
    print(f'{len(rows)} footprints / {sum(len(r[-1]) for r in rows)} pads from KiCad',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--catalog',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();snap(a.repo.resolve(),a.out,a.catalog)
