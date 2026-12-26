#!/usr/bin/env python3
"""Real KiCad Gerber demonstration: zero D03 != zero stencil apertures."""
import json,pathlib,subprocess,sys,os,re,collections,math
root=pathlib.Path(__file__).parent
src=pathlib.Path(sys.argv[1]).resolve();out=pathlib.Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
env=os.environ|{'XDG_CONFIG_HOME':str(out/'config'),'XDG_CACHE_HOME':str(out/'cache'),'XDG_DATA_HOME':str(out/'data')}
subprocess.run(['/usr/bin/python3',str(root/'gate.py'),str(src),str(out),'--layers','2','--mode','active','--paste-selftest'],check=True,env=env)
geo=json.load(open(out/'geometry.json'))
by={x.get('pad'):x for x in geo if x['code'] in ('smd_explicit_paste_aperture','smd_no_actual_paste_aperture','smd_automatic_and_explicit_paste_overlap')}
assert by['1']['code']=='smd_explicit_paste_aperture' and abs(by['1']['manual_overlap_mm2']-.36)<1e-4
assert by['2']['code']=='smd_no_actual_paste_aperture' and by['2']['manual_overlap_mm2']==0
assert by['3']['code']=='smd_automatic_and_explicit_paste_overlap' and by['3']['combined_union_mm2']>.4
ger=out/'gerber';ger.mkdir(exist_ok=True)
subprocess.run(['kicad-cli','pcb','export','gerbers','--layers','F.Paste','--output',str(ger)+'/',str(out/'boards/active_2L_001.kicad_pcb')],check=True,env=env)
txt=next(ger.glob('*.gtp')).read_text();dat={'G36_regions':txt.count('G36*'),'G37_regions':txt.count('G37*'),'D03_flashes':txt.count('D03*'),'aperture_defs':re.findall(r'%ADD[^%]+',txt)}
assert dat['G36_regions']==dat['G37_regions']==3 and dat['D03_flashes']==1 and any('1.398400X0.298400' in x for x in dat['aperture_defs'])
dat['gate_pad_classification']=by;dat['pass']=True
(out/'cam_test_result.json').write_text(json.dumps(dat,indent=2))
print('PASS: actual Gerber 3 filled regions +1 flash, pad1 explicit-only/complete, pad2 no actual overlap, pad3 auto+explicit union grows aperture. Counting D03 alone demonstrably wrong.')
