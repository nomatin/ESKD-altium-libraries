"""Independent build-level invalidation for stable CAD refs and same source revision."""
from pathlib import Path
import json, sys, tempfile, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from build_site import media_digest, stamp_asset_versions
class MediaVersionTests(unittest.TestCase):
    def test_digest_changes_for_bytes_and_names_not_timestamp(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);d=p/'assets/symbols';d.mkdir(parents=True);f=d/'ref.svg';f.write_bytes(b'old')
            h=media_digest(p,('symbols',));f.touch();self.assertEqual(h,media_digest(p,('symbols',)))
            f.write_bytes(b'new');h2=media_digest(p,('symbols',));self.assertNotEqual(h,h2)
            f.rename(d/'new-ref.svg');self.assertNotEqual(h2,media_digest(p,('symbols',)))
    def test_independent_2d_and_3d_version_stamping(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'data').mkdir()
            for k in ('symbols','footprints','boards','previews'):
                d=p/'assets'/k;d.mkdir(parents=True);(d/'f').write_bytes(k.encode())
            for f in ('graphics.json','models.json'):(p/'data'/f).write_text('{"sourceCommit":"same"}')
            stamp_asset_versions(p);a,b=(json.loads((p/'data'/f).read_text())['assetVersion'] for f in ('graphics.json','models.json'))
            (p/'assets/footprints/f').write_bytes(b'changed');stamp_asset_versions(p)
            self.assertNotEqual(a,json.loads((p/'data/graphics.json').read_text())['assetVersion'])
            self.assertEqual(b,json.loads((p/'data/models.json').read_text())['assetVersion'])
if __name__=='__main__':unittest.main()
