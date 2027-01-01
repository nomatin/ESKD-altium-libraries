"""Private subprocess fixture: native pcbnew Altium reader → one local assembly.
Invoked by check_3d_placement.py with /usr/bin/python3 (KiCad's Python)."""
import sys,json,gzip
from pathlib import Path
import pcbnew as p
if __name__=='__main__':
    root,dist,work=map(Path,sys.argv[1:]);m=json.loads((dist/'data/models.json').read_text())
    allm=[(k,v) for k,v in m['footprints'].items() if v['models']]
    chosen={k:v for k,v in allm if v['ref'] in ('USB4216-03-A_GCT','YAGEO_RC0805','CONNFLY_DS1021_1X03','ST_SOT23-6L')}
    nontrivial=max(allm,key=lambda kv:sum(abs(r)>.0001 for r in kv[1]['models'][0]['transform']['rotationDeg']))
    chosen[nontrivial[0]]=nontrivial[1]
    if len(chosen)<5:raise ValueError('Expected test family missing; update fixture explicitly')
    plugin=p.PCB_IO_MGR.FindPlugin(p.PCB_IO_MGR.ALTIUM_DESIGNER)
    for fid,r in chosen.items():
        fp=plugin.FootprintLoad(str(root/r['library']),r['ref']);board=p.BOARD();fp.SetReference('U1');fp.SetValue(r['ref']);board.Add(fp)
        raw=work/(fid+'.step');raw.write_bytes(gzip.decompress((dist/r['models'][0]['localUrl']).read_bytes()))
        for model in fp.Models():model.m_Filename=str(raw)
        fp.SetPosition(p.VECTOR2I(p.FromMM(50),p.FromMM(50)))
        e=p.PCB_SHAPE(board);e.SetShape(p.SHAPE_T_RECT);e.SetStart(p.VECTOR2I(p.FromMM(30),p.FromMM(30)));e.SetEnd(p.VECTOR2I(p.FromMM(70),p.FromMM(70)));e.SetWidth(p.FromMM(.05));e.SetLayer(p.Edge_Cuts);board.Add(e)
        p.SaveBoard(str(work/(fid+'.kicad_pcb')),board)
    (work/'cases.json').write_text(json.dumps(chosen))
