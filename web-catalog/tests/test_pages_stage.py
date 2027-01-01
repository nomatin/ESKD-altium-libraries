"""Static deployment split tests with explicitly synthetic miniature fixtures."""
import gzip
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from prepare_pages import stage, PAGES_NAME, ASSET_NAME


class PagesStageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/"dist"
        (self.source/"data").mkdir(parents=True)
        (self.source/"assets/models").mkdir(parents=True)
        (self.source/"assets/preview").mkdir()
        (self.source/"index.html").write_text("<!doctype html><title>test fixture only</title>")
        (self.source/".nojekyll").touch()
        (self.source/"assets/preview/card.txt").write_text("fixture")
        self.raw=self.model(b"ISO-10303-21;\n/* fixture A */",True)
        self.embedded=self.model(b"ISO-10303-21;\n/* fixture B */")
        self.manifest={"schemaVersion":1,"footprints":{"f-a":{"models":[self.raw]},"f-b":{"models":[self.embedded]},"f-c":{"models":[self.embedded]}}}
        self.write()

    def model(self,raw,tracked=False):
        sha=hashlib.sha256(raw).hexdigest()
        rel="assets/models/"+sha+".step.gz"
        (self.source/rel).write_bytes(gzip.compress(raw,mtime=0))
        result={"sha256":sha,"localUrl":rel,"source":{"kind":"repository-step" if tracked else "embedded-step"}}
        if tracked:result["url"]="https://raw.githubusercontent.com/nomatin/ESKD-altium-libraries/fixture/model.step"
        return result

    def write(self):
        (self.source/"data/models.json").write_text(json.dumps(self.manifest))

    def test_local_split_and_dedupe(self):
        dest=self.root/"local"
        report=stage(self.source,dest,None)
        self.assertEqual(report["uniquePayloads"],2)
        self.assertEqual(report["modelReferences"],3)
        self.assertFalse((dest/PAGES_NAME/"assets/models").exists())
        self.assertTrue((dest/PAGES_NAME/".nojekyll").exists())
        self.assertEqual(len(list((dest/ASSET_NAME).glob("*.step.gz"))),2)
        new=json.loads((dest/PAGES_NAME/"data/models.json").read_text())
        for fp in new["footprints"].values():
            for m in fp["models"]:
                self.assertTrue((dest/PAGES_NAME/m["localUrl"]).resolve().is_file())

    def test_production_reuses_source_step(self):
        dest=self.root/"production"
        report=stage(self.source,dest,"https://raw.githubusercontent.com/nomatin/ESKD-altium-libraries/asset-commit")
        self.assertEqual(report["directRepositoryStepLinks"],1)
        self.assertEqual(report["uniquePayloads"],1)
        new=json.loads((dest/PAGES_NAME/"data/models.json").read_text())
        self.assertNotIn("localUrl",new["footprints"]["f-a"]["models"][0])
        self.assertTrue(new["footprints"]["f-b"]["models"][0]["localUrl"].startswith("https://raw.githubusercontent.com/"))

    def test_invalid_digest_rejected_without_partial_publish(self):
        self.manifest["footprints"]["f-a"]["models"][0]["sha256"]="0"*64
        self.write()
        dest=self.root/"invalid"
        with self.assertRaises(ValueError):stage(self.source,dest,None)
        self.assertFalse(dest.exists())

    def test_replace_only_generated_output(self):
        dest=self.root/"local";stage(self.source,dest,None)
        (dest/PAGES_NAME/"old-preview.txt").write_text("fixture")
        stage(self.source,dest,None,replace=True)
        self.assertFalse((dest/PAGES_NAME/"old-preview.txt").exists())
        unrelated=self.root/"unrelated";unrelated.mkdir()
        (unrelated/"private.txt").write_text("fixture")
        with self.assertRaises(FileExistsError):stage(self.source,unrelated,None,replace=True)
        self.assertTrue((unrelated/"private.txt").is_file())


if __name__=="__main__":
    unittest.main()
