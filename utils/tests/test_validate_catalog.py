"""Regression tests. Test against a copied subset of actual library files.

The fixture uses real OLE patterns from the installed library, not mock names.
Never mutates a source library.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate_catalog as vc

ROOT = Path(__file__).resolve().parents[2]


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.headers = sorted(vc.REQUIRED | vc.SIM_FIELDS |
                              {"MPN", "Manufacturer", "Datasheet", "NotesFull", "Notes", "Notes_2"})
        self.row = {
            "ID": "R0001", "MPN": "Test fixture", "Manufacturer": "Fixture",
            "Comment": "R", "CommentBase": "R", "Description": "Fixture",
            "Library Path": "Symbols/MY_LIB_Resistors_IEC.SchLib", "Library Ref": "R",
            "Footprint Path": "Footprints/MY_LIB_Shunts.PcbLib", "Footprint Ref": "",
            "Sim File": "Simulation/Resistors/MY_LIB_IDEAL_R.ckt",
            "Sim Model Name": "MY_LIB_IDEAL_R", "Sim Netlist": "@DESIGNATOR %1 %2 @MODEL PARAMS: Rvalue=1",
            "Sim Port Map": "(1:1),(2:2)", "Sim Kind": "General",
            "Sim SubKind": "Spice Subcircuit", "Sim Spice Prefix": "X",
            "Datasheet": "Datasheets/YAGEO_RC_L.pdf", "NotesFull": "a" * 250,
            "Notes": "a" * 240, "Notes_2": "a" * 10,
        }
        for field in [*vc.PATH_FIELDS, "Datasheet"]:
            dest = self.root / self.row[field]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / self.row[field], dest)
        self.row["Footprint Ref"] = sorted(vc.ole_names(self.root / self.row["Footprint Path"], "Footprint Path"))[0]

    def write(self, iec_mutation=None, fieldmap_mutation=None):
        for stem in ("MY_LIB", "MY_LIB_IEC"):
            row = self.row.copy()
            if iec_mutation and stem == "MY_LIB_IEC":
                row.update(iec_mutation)
            w = openpyxl.Workbook()
            w.active.title = "Fixture"
            headers = ["ID"] + [x for x in self.headers if x != "ID"]
            w.active.append(headers)
            w.active.append([row.get(h) for h in headers])
            w.save(self.root / (stem + ".xlsx"))
            maps = []
            for i, key in enumerate(headers, 1):
                name = f"[{key}]" if key in vc.INTRINSIC else key
                if key == "NotesFull":
                    continue
                maps.append(f"[FieldMap{i}]\nOptions=FieldName=Fixture$.{key}|TableNameOnly=Fixture$|FieldNameOnly={key}|FieldType={0 if key == 'ID' else 1}|ParameterName={name}")
            ddl = (f'[DatabaseLinks]\nConnectionString=Provider=Microsoft.ACE.OLEDB.12.0;Data Source=C:\\Test\\{stem}.xlsx;Extended Properties="Excel 12.0 Xml;HDR=YES;IMEX=1";\n'
                   "[Table1]\nTableName=Fixture$\nEnabled=True\n" + "\n".join(maps) + "\n")
            if fieldmap_mutation and stem == "MY_LIB_IEC":
                ddl = fieldmap_mutation(ddl)
            (self.root / (stem + ".DbLib")).write_text(ddl, encoding="utf-8")

    def failures(self):
        return vc.validate(self.root)["failures"]

    def test_baseline(self):
        self.write()
        self.assertEqual(self.failures(), [])

    def test_missing_binary_footprint(self):
        self.write({"Footprint Ref": "NONEXISTENT"})
        self.assertTrue(any("binary reference not found" in x for x in self.failures()))

    def test_missing_symbol(self):
        self.write({"Library Ref": "NONEXISTENT"})
        self.assertTrue(any("binary reference not found" in x for x in self.failures()))

    def test_invalid_spice_model(self):
        self.write({"Sim Model Name": "NONEXISTENT"})
        self.assertTrue(any("absent from model file" in x for x in self.failures()))

    def test_duplicate_spice_ports(self):
        self.write({"Sim Port Map": "(1:1),(2:1)"})
        self.assertTrue(any("Sim Port Map does not map" in x for x in self.failures()))

    def test_reversed_netlist_ports(self):
        self.write({"Sim Netlist": "@DESIGNATOR %2 %1 @MODEL PARAMS: Rvalue=1"})
        self.assertTrue(any("Sim Netlist does not reference" in x for x in self.failures()))

    def test_unbound_macro(self):
        self.write({"Sim Netlist": "@DESIGNATOR %1 %2 @MODEL PARAMS: Rvalue=@MISSING"})
        self.assertTrue(any("macro @MISSING" in x for x in self.failures()))

    def test_incomplete_model(self):
        self.write({"Sim File": None})
        self.assertTrue(any("orphaned SPICE metadata" in x for x in self.failures()))

    def test_disabled_table(self):
        self.write(fieldmap_mutation=lambda x: x.replace("Enabled=True", "Enabled=False"))
        self.assertTrue(any("table disabled" in x for x in self.failures()))

    def test_intrinsic_mapping(self):
        self.write(fieldmap_mutation=lambda x: x.replace("ParameterName=[Footprint Ref]", "ParameterName=Footprint Ref"))
        self.assertTrue(any("Footprint Ref mapping is not intrinsic" in x for x in self.failures()))

    def test_wrong_workbook_connection(self):
        self.write(fieldmap_mutation=lambda x: x.replace("MY_LIB_IEC.xlsx", "MY_LIB.xlsx"))
        self.assertTrue(any("matching workbook" in x for x in self.failures()))

    def test_missing_mapping(self):
        self.write(fieldmap_mutation=lambda x: "\n".join(l for l in x.splitlines() if "FieldNameOnly=Footprint Ref|" not in l))
        self.assertTrue(any("Footprint Ref: expected one" in x for x in self.failures()))

    def test_uncached_formula(self):
        self.write({"CommentBase": "=1+1"})
        self.assertTrue(any("uncached formula CommentBase" in x for x in self.failures()))

    def test_notes_truncated(self):
        self.write({"Notes_2": "a"})
        self.assertTrue(any("Notes split" in x for x in self.failures()))

    def test_missing_instance_tokens(self):
        self.write({"Sim Netlist": "bogus %1 %2 PARAMS: Rvalue=1"})
        self.assertTrue(any("mandatory instance tokens" in x for x in self.failures()))

    def test_nonexistent_symbol_pin(self):
        self.write({"Sim Port Map": "(99:1),(100:2)"})
        self.assertTrue(any("nonexistent symbol pins" in x for x in self.failures()))

    def test_divergent_macro_values(self):
        self.headers.append("Value")
        self.row.update({"Value": "1R", "Sim Netlist": "@DESIGNATOR %1 %2 @MODEL PARAMS: Rvalue=@VALUE"})
        self.write({"Value": "10R"})
        self.assertTrue(any("macro @VALUE values differ" in x for x in self.failures()))

    def test_missing_help_link(self):
        self.headers.append("HelpURL")
        self.write({"HelpURL": r"C:\Old\Datasheets\not-found.pdf"})
        self.assertTrue(any("unresolved HelpURL" in x for x in self.failures()))

    def test_nested_datasheets_path(self):
        self.assertEqual(vc.local_path(self.root, r"D:\Datasheets\Library\Datasheets\YAGEO_RC_L.pdf",
                                       "Datasheets", legacy_datasheet=True),
                         self.root / "Datasheets/YAGEO_RC_L.pdf")

    def test_paths_stay_in_folder(self):
        self.assertIsNone(vc.local_path(self.root, "Symbols/../outside", "Symbols"))
        self.assertIsNone(vc.local_path(self.root, "/tmp/Symbols/file", "Symbols"))
        self.assertIsNotNone(vc.local_path(self.root, r"C:\Old\Datasheets\file.pdf", "Datasheets", legacy_datasheet=True))


if __name__ == "__main__":
    unittest.main()
