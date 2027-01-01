"""Public data contract + source-grounded checks; no network, no library writes."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import build_catalog as gen
from schema import asset_id


def sources(ident="A0001", maker="Acme", mpn="CH111", package="0603"):
    en = dict(ID=ident, MPN=mpn, Manufacturer=maker, Package=package, Description="Описание", Value="123")
    en.update({"Library Path": r"Symbols\test.SchLib", "Library Ref": "U", "Footprint Path": "Footprints/test.PcbLib", "Footprint Ref": "0603"})
    ie = dict(en, Description="Description", Power="1 mW")
    ie.update({"Library Path": "Symbols/test_IEC.SchLib"})
    return en, ie


def make_fixtures(records):
    a = {r["ID"]: r for r, _ in records}
    b = {r["ID"]: r for _, r in records}
    loc = [{k: (s, n) for n, k in enumerate(a, 2)} for s in ("Новый раздел", "IEC New section")]
    return [a, b], loc


def assemble(records):
    db, loc = make_fixtures(records)
    return gen.assemble(db, loc, {"sourceBaseUrl": "https://github.com/x/y/blob/"+"f"*40+"/"}, lambda *args: None)


def tiny_native_catalog(root):
    for path in ["utils/validate_catalog.py", "Symbols/MY_LIB_Special.SchLib",
                 "Symbols/MY_LIB_Special_IEC.SchLib", "Footprints/MY_LIB_TestPoints.PcbLib"]:
        (root/path).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(HERE.parent/path,root/path)
    for stem,sym,tab in (("MY_LIB","MY_LIB_Special", "Точки"),("MY_LIB_IEC","MY_LIB_Special_IEC","Test points")):
        keys=["ID", "Comment", "CommentBase", "Description", "Library Ref", "Library Path",
              "Footprint Ref", "Footprint Path"]
        vals=["TP0001","Test","Test","Test","TestPoint","Symbols/"+sym+".SchLib","TestPoint_Pad_D1.0mm","Footprints/MY_LIB_TestPoints.PcbLib"]
        wb = gen.openpyxl.Workbook(); ws=wb.active; ws.title=tab
        ws.append(keys); ws.append(vals); wb.save(root/(stem+".xlsx"));wb.close()
        ddl = ['[DatabaseLinks]',
            f'ConnectionString=Provider=Microsoft.ACE.OLEDB.12.0;Data Source={stem}.xlsx;Extended Properties="Excel 12.0 Xml;HDR=YES;IMEX=1";',
            '[Table1]',f'TableName={tab}$','Enabled=True']
        for i,key in enumerate(keys,1):
            intrinsic = key in ("Description","Library Path","Library Ref","Footprint Path","Footprint Ref")
            parameter="["+key+"]" if intrinsic else key
            ddl.extend([f"[FieldMap{i}]",f"Options=FieldName={tab}$.{key}|TableNameOnly={tab}$|FieldNameOnly={key}|FieldType={0 if key=='ID' else 1}|ParameterName={parameter}"])
        (root/(stem+".DbLib")).write_text("\n".join(ddl))


class UnitDataContract(unittest.TestCase):
    def test_exact_paired_geometry_dedup_not_mpn(self):
        a,b = sources()
        c,d = sources("A0002", mpn="OTHER")
        e,f = sources("A0003", mpn=a["MPN"])
        e["Footprint Ref"] = f["Footprint Ref"] = "0805"
        i,_ = assemble([(a,b),(c,d),(e,f)])
        self.assertEqual(len(i["cards"]), 2)
        ei = {e["id"]: e for e in i["entries"]}
        self.assertEqual(ei["A0001"]["cardId"], ei["A0002"]["cardId"])
        self.assertNotEqual(ei["A0001"]["cardId"], ei["A0003"]["cardId"])
        self.assertEqual(ei["A0001"]["mpn"], ei["A0003"]["mpn"])
        ca = next(c for c in i["cards"] if c["id"] == ei["A0001"]["cardId"])
        self.assertEqual(len(ca["seriesIds"]), 2)
        self.assertEqual(set(ca["entryIds"]), {"A0001", "A0002"})

    def test_new_category_and_explicit_family(self):
        a,b = sources(mpn="M1")
        a.update(Series="MXA")
        b.update(Series="MXA")
        i,_ = assemble([(a,b)])
        self.assertEqual(i["categories"][0]["name"], "Новый раздел")
        self.assertEqual(i["categories"][0]["series"][0]["name"], "Acme MXA")
        self.assertEqual(i["categories"][0]["series"][0]["count"], 1)

    def test_missing_mpn_and_null_override(self):
        a,b = sources(mpn=None, maker=None)
        a["Notes"] = "Только ЕСКД"
        i,d = assemble([(a,b)])
        e = i["entries"][0]
        self.assertEqual(e["mpn"], "")
        detail = next(iter(d.values()))[e["id"]]
        self.assertIn("Description", e["searchAliases"])
        self.assertIsNone(detail["iecOverrides"]["Notes"])
        self.assertEqual(detail["iecOverrides"]["Power"], "1 mW")

    def test_zero_and_false_fields_not_discarded(self):
        a,b = sources()
        a["NumericalValue"] = b["NumericalValue"] = 0.0
        a["BooleanValue"] = b["BooleanValue"] = False
        i,d = assemble([(a,b)])
        params = next(iter(d.values()))["A0001"]["parameters"]
        self.assertIs(params["BooleanValue"], False)
        self.assertEqual(params["NumericalValue"], 0)

    def test_order_and_storage_paths_stable_by_identity(self):
        records = [sources("A0010"), sources("A0002"), sources("A0011")]
        a,_ = assemble(records)
        b,_ = assemble(list(reversed(records)))
        self.assertEqual([x["id"] for x in a["entries"]], ["A0002", "A0010", "A0011"])
        for k in ("entries", "cards", "categories"):
            self.assertEqual(a[k], b[k])

    def test_cross_edition_missing_id_and_physical_difference_fail(self):
        x,y = sources()
        db,loc = make_fixtures([(x,y)])
        with self.assertRaisesRegex(gen.CatalogError,"ID set mismatch"):
            gen.assemble([db[0], {}], loc, {}, lambda *args: None)
        y["Footprint Ref"] = "0805"
        with self.assertRaisesRegex(gen.CatalogError, "footprint mismatch"):
            assemble([(x,y)])

    def test_no_private_credentials_and_non_http_links(self):
        for v in ("https://user:pass@example.org/a", "file:///private/x", "javascript:void(0)",
                  "https://a.org/a?access_token=secret", "http://a.org/a\nnext", "https://a@example.org/"):
            with self.subTest(v=v), self.assertRaises(gen.CatalogError):
                gen.safe_url(v)
        self.assertEqual(gen.safe_url("https://a.org/data?a=b"), "https://a.org/data?a=b")
        a,b=sources()
        for v in (r"read C:\Users\staff\confidential.xlsx", "/home/user/a", r"\\private\finance", "file:///local"):
            with self.subTest(v=v), self.assertRaisesRegex(gen.CatalogError,"Unexpected local path"):
                gen.clean_params(dict(a, Notes=v), lambda *args: None)

    def test_recover_only_unambiguous_repository_files(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            file=root/"Datasheets"/"Vendor A"/"part with spaces.pdf"; file.parent.mkdir(parents=True)
            file.write_bytes(b"%PDF-")
            self.assertEqual(gen.clean_local(root, r"C:\Users\Name\Project\Datasheets\Vendor A\part with spaces.pdf", "Datasheets"), "Datasheets/Vendor A/part with spaces.pdf")
            for bad in ("/home/user/other.pdf", "../Datasheets/Vendor A/part with spaces.pdf", "Datasheets/no-such.pdf"):
                with self.subTest(bad=bad), self.assertRaises(gen.CatalogError):
                    gen.clean_local(root, bad, "Datasheets")
            path=root/"Datasheets"/"nested"/"Datasheets"/"Vendor A"/file.name
            path.parent.mkdir(parents=True); path.write_bytes(b"%PDF-")
            with self.assertRaises(gen.CatalogError):
                gen.clean_local(root, str(path),"Datasheets")

    def test_native_in_library_ref_is_required_even_when_file_exists(self):
        # A tiny valid fixture uses the actual native TP symbols and footprint.
        # Mutate just a ref (keep workbook, schema and file paths valid).
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            tiny_native_catalog(root)
            db,_=gen.read_sources(root)
            self.assertEqual(list(db[1]),["TP0001"])
            target=root/"MY_LIB.xlsx"
            for column in (5,7):
                wb=gen.openpyxl.load_workbook(target); w=wb.active
                original=w.cell(2,column).value
                w.cell(2,column).value="REF_NOT_PRESENT"; wb.save(target); wb.close()
                with self.assertRaisesRegex(gen.CatalogError,"binary reference not found"):
                    gen.read_sources(root)
                wb=gen.openpyxl.load_workbook(target); wb.active.cell(2,column).value=original
                wb.save(target); wb.close()

    def test_actual_local_commit_addition_removal_rebuilds(self):
        # Exercise the same generator on three REAL local commits, no remote
        # and no push. Source libraries under review are never changed.
        with tempfile.TemporaryDirectory() as rootname, tempfile.TemporaryDirectory() as outname:
            root=Path(rootname); out=Path(outname)
            tiny_native_catalog(root)
            git=lambda *args: subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True,text=True)
            git("init","-q"); git("config","user.name","Catalog QA");git("config","user.email","qa@example.invalid")
            git("config","commit.gpgsign","false")
            def commit(label):
                git("add","--","MY_LIB.xlsx","MY_LIB_IEC.xlsx","MY_LIB.DbLib","MY_LIB_IEC.DbLib","Symbols","Footprints","utils")
                git("commit","-qm",label)
                return git("rev-parse","HEAD").stdout.strip()
            def build(label, ids):
                expected=commit(label)
                result=gen.build_catalog(root,out,github_repo="fixture/catalog")
                self.assertEqual(result["commit"],expected)
                obj=json.loads((out/"data/catalog.json").read_text())
                self.assertEqual({e["id"]for e in obj["entries"]},set(ids))
                self.assertEqual(result["counts"]["cards"],1)
                live={e["detailsUrl"]for e in obj["entries"]}
                files={x.relative_to(out).as_posix()for x in (out/"data/details").glob("*.json")}
                self.assertEqual(live,files)
                return live
            a=build("initial",["TP0001"])
            for p in (root/"MY_LIB.xlsx",root/"MY_LIB_IEC.xlsx"):
                wb=gen.openpyxl.load_workbook(p);w=wb.active; values=list(next(w.iter_rows(min_row=2,values_only=True)))
                values[0]="TP0002";w.append(values);wb.save(p);wb.close()
            with self.assertRaisesRegex(gen.CatalogError,"differ from pinned commit"):
                gen.build_catalog(root,out,github_repo="fixture/catalog")
            b=build("add position, reuse geometry",["TP0001","TP0002"])
            self.assertTrue(a.isdisjoint(b))
            for p in (root/"MY_LIB.xlsx",root/"MY_LIB_IEC.xlsx"):
                wb=gen.openpyxl.load_workbook(p);wb.active.delete_rows(2);wb.save(p);wb.close()
            c=build("remove position",["TP0002"])
            self.assertTrue(b.isdisjoint(c))

    def test_real_workbook_duplicate_id(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); wb=gen.openpyxl.Workbook(); ws=wb.active
            ws.append(["ID", "Description"]); ws.append(["A1","one"]); ws.append(["A1","two"])
            wb.save(root/"demo.xlsx"); wb.close()
            with self.assertRaisesRegex(gen.CatalogError,"Duplicate/invalid ID"):
                gen.coords(root,"demo")

    def test_output_will_not_touch_source(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for d in (root, root/"Symbols", root/"3D"/"temp", root/".git"/"preview"):
                with self.assertRaisesRegex(gen.CatalogError,"Refusing to overwrite"):
                    gen.build_catalog(root,d)

    def test_links_percent_encoding_and_original_param_coverage(self):
        a,b=sources()
        a["Datasheet"]=b["Datasheet"]=r"C:\path\Datasheets\folder x\Я#1.pdf"
        norm=lambda value,folder: "Datasheets/folder x/Я#1.pdf"
        db,loc=make_fixtures([(a,b)])
        base="https://github.com/x/y/blob/"+("0"*40)+"/"
        i,d=gen.assemble(db,loc,{"sourceBaseUrl":base},norm)
        url=i["entries"][0]["datasheet"]["url"]
        self.assertEqual(url,base+"Datasheets/folder%20x/%D0%AF%231.pdf")
        en=next(iter(d.values()))["A0001"]
        self.assertEqual(en["links"][0]["url"],url)


class LiveCatalogRoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = HERE.parent
        cls.workdir = tempfile.TemporaryDirectory()
        cls.dist = Path(cls.workdir.name)
        cls.meta = gen.build_catalog(cls.root, cls.dist)
        cls.cat = json.loads((cls.dist/"data/catalog.json").read_text())
        cls.entries = {e["id"]: e for e in cls.cat["entries"]}
        cls.cards = {e["id"]: e for e in cls.cat["cards"]}
        cls.cache = {}

    @classmethod
    def tearDownClass(cls):
        cls.workdir.cleanup()

    def detail(self, e):
        if e["detailsUrl"] not in self.cache:
            f=self.dist/e["detailsUrl"]
            self.assertEqual(f.stem.split("-")[1],gen.hashlib.sha256(f.read_bytes()).hexdigest()[:16])
            shard=json.loads(f.read_text())
            self.assertEqual(shard["commit"], self.meta["commit"])
            self.cache[e["detailsUrl"]] = shard["entries"]
        return self.cache[e["detailsUrl"]][e["id"]]

    def test_counts_are_derived_from_strong_invariants(self):
        counts = self.cat["build"]["counts"]
        self.assertEqual(len(self.entries), counts["entries"])
        self.assertEqual(set(self.entries), {i for c in self.cards.values() for i in c["entryIds"]})
        self.assertEqual(sum(len(c["entryIds"]) for c in self.cards.values()),len(self.entries))
        self.assertEqual(len(self.cards), counts["cards"])
        self.assertEqual(len({c["footprintId"] for c in self.cards.values()}), counts["footprints"])
        self.assertEqual(len({c[k] for c in self.cards.values() for k in ("eskdSymbolId", "iecSymbolId")}), counts["symbols"])
        for e in self.entries.values():
            c = self.cards[e["cardId"]]
            self.assertIn(e["id"], c["entryIds"])
            self.assertIn(e["seriesId"], c["seriesIds"])
            for sc,kd,field in (("eskd","symbol","eskdSymbolId"),("iec","symbol","iecSymbolId"),("footprint","footprint","footprintId")):
                ref = e["source"][sc]
                self.assertEqual(c[field],asset_id(ref["library"],ref["ref"],kd))
                self.assertTrue((self.root/ref["library"]).is_file())

    def test_category_and_series_filters_reconcile(self):
        for g in self.cat["categories"]:
            filtered=[e for e in self.entries.values() if e["categoryId"]==g["id"]]
            self.assertEqual(len(filtered),g["count"])
            self.assertEqual(len({e["cardId"]for e in filtered}),g["cardCount"])
            for s in g["series"]:
                es=[e for e in filtered if e["seriesId"]==s["id"]]
                self.assertEqual(len(es),s["count"])
                self.assertEqual(len({e["cardId"]for e in es}),s["cardCount"])

    def test_all_fields_reconstructed_in_both_languages(self):
        expected_ids = set(self.entries)
        for standard, stem in (("eskd","MY_LIB"),("iec","MY_LIB_IEC")):
            wb = gen.openpyxl.load_workbook(self.root/(stem+".xlsx"),read_only=True,data_only=True)
            seen=set()
            try:
                resolve=lambda value,folder:gen.clean_local(self.root,value,folder)
                resolve = gen.lru_cache(maxsize=None)(resolve)
                for ws in wb:
                    rows=ws.values; headers=next(rows)
                    for n, r in enumerate(rows,2):
                        if not r[0]:
                            continue
                        entry=self.entries[r[0]]; seen.add(r[0]); detail=self.detail(entry)
                        self.assertEqual(detail["row"][standard],n)
                        expected=gen.clean_params(dict(zip(headers,r)),resolve)
                        got=detail["parameters"].copy()
                        if standard=="iec":
                            got.update(detail["iecOverrides"])
                            got={k:v for k,v in got.items()if v is not None}
                        self.assertDictEqual(got,expected,msg=f"{standard} {r[0]}")
            finally:
                wb.close()
            self.assertEqual(seen,expected_ids)

    def test_exact_snapshot_numbers_as_regression_only(self):
        if self.meta["commit"] != "c2efeb59c35eb385a3fac0bb9eaf8794073a0cf2":
            self.skipTest("Different snapshot: dynamic generator must accept future data")
        c=self.cat["build"]["counts"]
        for k, n in {"entries":2003,"cards":454,"categories":14,"symbols":358,"footprints":444,"spiceEntries":1581,"withoutDatasheet":4,"remoteOnlyDatasheetEntries":1}.items():
            self.assertEqual(c[k],n,k)
        self.assertEqual(sum(e["mpn"]=="DS1021" for e in self.entries.values()),80)
        self.assertEqual(sum(not e["mpn"] for e in self.entries.values()),3)
        self.assertEqual(self.cat["categories"][-1]["id"],"connectors")

    def test_no_private_paths_or_unexpected_output_references(self):
        for file in self.dist.rglob("*.json"):
            text=file.read_text()
            self.assertIsNone(gen.PRIVATE_PATH.search(text),file.name)
        for e in self.entries.values():
            self.assertRegex(e["detailsUrl"],r"^data/details/[a-f0-9]{2}-[a-f0-9]{16}\.json$")
            if p := e["datasheet"].get("path"):
                self.assertTrue((self.root/p).is_file())
                self.assertTrue(e["datasheet"]["url"].startswith(self.meta["sourceBaseUrl"]))
        main=(self.dist/"data/catalog.json").read_bytes()
        self.assertLess(len(gzip.compress(main,mtime=0))/len(main),0.35)

    def test_reproducible_build_no_stale_random_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            second=gen.build_catalog(self.root,out,commit=self.meta["commit"])
            self.assertEqual(self.meta,second)
            files=sorted(p.relative_to(out)for p in out.rglob("*.json"))
            self.assertEqual(files,sorted(p.relative_to(self.dist)for p in self.dist.rglob("*.json")))
            for rel in files:
                self.assertEqual((self.dist/rel).read_bytes(),(out/rel).read_bytes(),str(rel))


if __name__=="__main__":
    unittest.main()
