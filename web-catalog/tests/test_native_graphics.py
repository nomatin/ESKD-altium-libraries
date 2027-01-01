"""Small regression fixtures rendered from the checkout, not saved screenshots."""
import io
import sys
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'web-catalog'/'tools'))
from PIL import Image
from altium_monkey import AltiumPcbLib,AltiumSchLib
from graphics.footprints import render_footprint
from graphics.symbols import configure_fonts,render_symbol
from schema import asset_id

class NativeGraphicTests(unittest.TestCase):
    def generate_footprint(self,library,ref):
        dest=Path(self.enterContext(tempfile.TemporaryDirectory()))
        f=AltiumPcbLib(ROOT/library)
        id=asset_id(library,ref,'footprint')
        v=render_footprint(f,ref,dest,'assets/footprints',id)
        root=ET.parse(dest/(id+'.svg')).getroot()
        self.assertEqual(root.get('data-unit-nm'),'1000000')
        self.assertEqual(sorted(l['id'] for l in v['layers']),sorted(g.get('data-layer') for g in root if g.get('data-layer')))
        with Image.open(dest/(id+'-preview.webp')) as thumb:
            self.assertEqual(thumb.format,'WEBP')
            self.assertLessEqual(max(thumb.size),320)
        return v,root
    def test_nonconductive_native_pad_on_courtyard_is_not_a_pin(self):
        v,r=self.generate_footprint('Footprints/PBL - SMD Packages.PcbLib','YAGEO_RC0805')
        self.assertEqual((v['nativePadRecords'],v['padCount'],v['conductivePadCount']),(3,2,2))
        labels=r.find(".//*[@data-layer='pad-labels']")
        self.assertEqual(sorted(t.text for t in labels),['1','2'])
        mech=r.find(".//*[@data-layer='mechanical15']")
        self.assertIsNotNone(mech.find('{*}circle'))
        top=r.find(".//*[@data-layer='top']")
        self.assertEqual(len([s for s in top if s.find('{*}title') is not None]),2)
    def test_npth_and_slot_profiles(self):
        v,r=self.generate_footprint('Footprints/MY_LIB_Connectors_GCT.PcbLib','USB4110-GF-A_GCT')
        self.assertEqual(v['npthCount'],2)
        self.assertEqual(v['padCount']-v['conductivePadCount'],2)
        self.assertTrue({'13','14'}.isdisjoint({t.text for t in r.find(".//*[@data-layer='pad-labels']")}))
        g=r.find(".//*[@data-layer='drills']")
        clip=r.find('.//{*}clipPath');self.assertEqual(len(clip),len(g))
        for mask,ring in zip(clip,g):
            for attr in ('cx','cy','r','d'):
                self.assertEqual(mask.get(attr),ring.get(attr))
        v,r=self.generate_footprint('Footprints/MY_LIB_Connectors_GCT.PcbLib','USB4085-GF-A_GCT')
        self.assertEqual((v['holeCount'],v['npthCount'],v['slotCount']),(20,0,4))
    def test_exact_native_diode_ink_and_cap_exceptions(self):
        dest=Path(self.enterContext(tempfile.TemporaryDirectory()))
        configure_fonts()
        lib='Symbols/MY_LIB_Semiconductors_IEC.SchLib'; source=AltiumSchLib(ROOT/lib)
        for ref,expected in [('Schottky_AK',1),('Schottky_CC_123',0)]:
            id=asset_id(lib,ref,'symbol'); v=render_symbol(source,ref,dest,'assets/symbols',id)
            self.assertEqual(sum(n.get('kind')=='catalog-only-hook-cap' for n in v.get('presentationNotes',())),expected)
            self.assertEqual(v['status'],'ready')
            svg=ET.parse(dest/Path(v['views'][0]['svg']).name).getroot()
            self.assertIsNone(svg.find('.//{*}text'))
            self.assertIsNotNone(svg.find('.//{*}line'))
if __name__=='__main__':unittest.main()
