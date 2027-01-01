"""Small cache unit tests. Larger end-to-end replay is graphics_cache_integration.py."""
import tempfile
import unittest
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'web-catalog'/'tools'))
from graphics import asset_cache as cache

class GraphicsCache(unittest.TestCase):
    def test_graph_changes_invalidate_identity(self):
        names=[('R','s-a'),('R2','s-b')]
        key=lambda sg,rev,rs:cache.cache_key(sg,'symbol','Symbols/S.SchLib',rev,rs)
        self.assertEqual(key('a','1',names),key('a','1',list(reversed(names))))
        for sg,rev,rs in [('b','1',names),('a','2',names),('a','1',names[:1])]:
            self.assertNotEqual(key('a','1',names),key(sg,rev,rs))
    def test_cached_data_is_validated_and_output_is_independent_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'generated';source.mkdir();dest=root/'readback';entry=root/'cache'/'samplekey'
            prefix='assets/footprints/';fid='f-abc';ref='Test';lib='Footprints/A.PcbLib'
            rows={fid:{'status':'ready','ref':ref,'library':lib,'svg':prefix+fid+'.svg','preview':prefix+fid+'-preview.webp'}}
            for name in (fid+'.svg',fid+'-preview.webp'):(source/name).write_bytes(b'controlled test payload')
            cache.write(entry,'samplekey','footprint',rows,source)
            self.assertEqual(cache.read(entry,'samplekey','footprint',lib,[(ref,fid)],dest),rows)
            (dest/(fid+'.svg')).write_bytes(b'changed build output')
            self.assertEqual((entry/(fid+'.svg')).read_bytes(),b'controlled test payload')
            (entry/(fid+'.svg')).write_bytes(b'bad cache blob')
            self.assertIsNone(cache.read(entry,'samplekey','footprint',lib,[(ref,fid)],dest))
if __name__=='__main__':unittest.main()
