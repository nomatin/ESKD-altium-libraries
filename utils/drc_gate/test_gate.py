#!/usr/bin/env python3
"""Verify intentionally invalid synthetic fixture is detected (not a clean-board smoke)."""
import json,pathlib,subprocess,sys,os
root=pathlib.Path(__file__).parent
src=pathlib.Path(sys.argv[1]).resolve();out=pathlib.Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
env=os.environ|{'XDG_CONFIG_HOME':str(out/'config'),'XDG_CACHE_HOME':str(out/'cache'),'XDG_DATA_HOME':str(out/'data')}
subprocess.run(['/usr/bin/python3',str(root/'gate.py'),str(src),str(out),'--layers','2','--mode','active','--selftest'],check=True,env=env)
d=json.load(open(out/'summary.json'));raw=json.load(open(out/'raw.json'));geo=json.load(open(out/'geometry.json'))
assert d['screened']['footprints']==1 and d['screened']['pads']==4
assert set(('annular_width','clearance','silk_over_copper','solder_mask_bridge')) <= set(d['drc_categories'])
assert any("JLC distinct SMD pad clearance" in x['description'] and '0.1500' in x['description'] for x in raw)
assert set(('npth_drill_width','pth_slot_width','pth_slot_ratio','smd_no_paste_layer','smd_no_actual_paste_aperture','silk_graphic_width','silk_to_open_mask','mask_opening_gap','mask_to_foreign_copper_screen','smd_copper_gap','silk_text_to_legend'))<=set(d['supplement_categories'])
assert any(x['code']=='silk_to_open_mask' and x['nearest_kind']=='graphic' and 0<x['distance']<.15 for x in geo)
assert any(x['code']=='silk_to_open_mask' and x['nearest_kind']=='pad' and x['distance']==0 for x in geo)
print('PASS: intentionally broken pad clearances, solder mask, explicit mask artwork, annular, slot, drilling, paste, silk width and silk proximity all detected.')
