"""Portable staging tests with a real XLSX and paths containing ampersands."""
import sys
import tempfile
import unittest
from pathlib import Path, PureWindowsPath
import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_local_catalog as pc

class RelocationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        folder = self.root / "Datasheets"
        folder.mkdir()
        (folder / "test.pdf").write_bytes(b"fixture")
        self.windows = PureWindowsPath(r"D:\Board & Design\Lib")
        self.source = self.root / "test.xlsx"
        w = openpyxl.Workbook()
        w.active.append(["ID", "Datasheet", "HelpURL", "Formula"])
        w.active.append(["R1", r"C:\Old\Datasheets\test.pdf", r"Datasheets\test.pdf", "=1+2"])
        w.active.append(["R2", "https://example.org/file", None, "=SUM(1,2)"])
        w.save(self.source)

    def test_xlsx_rebase_and_original_unchanged(self):
        old = pc.sha(self.source)
        dst = self.root / "candidate.xlsx"
        counts = pc.copy_rebased_xlsx(self.root, self.windows, self.source, dst)
        w = openpyxl.load_workbook(dst, data_only=False)
        self.assertEqual(w.active["B2"].value, r"D:\Board & Design\Lib\Datasheets\test.pdf")
        self.assertEqual(w.active["C2"].value, w.active["B2"].value)
        self.assertEqual(w.active["B3"].value, "https://example.org/file")
        self.assertEqual(w.active["D2"].value, "=1+2")
        self.assertEqual(counts["Datasheet"], 1)
        self.assertEqual(pc.sha(self.source), old)
        w.close()

    def test_unknown_local_path_fails(self):
        with self.assertRaises(ValueError):
            pc.new_value(self.root, self.windows, "Datasheet", r"C:\Old\Datasheets\missing.pdf")

    def test_relative_target_fails(self):
        with self.assertRaises(ValueError):
            pc.target_path("relative")

    def test_invalid_connection_delimiter_fails(self):
        with self.assertRaises(ValueError):
            pc.target_path(r"D:\Bad;Name")

    def test_reserved_windows_segments(self):
        for path in (r"D:\Bad?Name", r"D:\CON\Lib", r"D:\Lib.", r"D:\a:b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                pc.target_path(path)

    def test_local_hyperlink_relationship_rejected(self):
        w = openpyxl.load_workbook(self.source)
        w.active["B2"].hyperlink = r"C:\Old\Datasheets\test.pdf"
        w.save(self.source)
        w.close()
        with self.assertRaisesRegex(ValueError, "external hyperlink"):
            pc.copy_rebased_xlsx(self.root, self.windows, self.source, self.root / "invalid.xlsx")

    def test_dblib_rebase(self):
        source = self.root / "MY_LIB.DbLib"
        source.write_bytes(b'[DatabaseLinks]\r\nConnectionString=Provider=Microsoft.ACE.OLEDB.12.0;Data Source=C:\\Old\\MY_LIB.xlsx;Extended Properties="Excel 12.0 Xml;HDR=YES;IMEX=1";\r\n')
        target = self.root / "out.DbLib"
        pc.copy_rebased_dblib(self.windows, source, target, "MY_LIB")
        self.assertIn(b'Data Source=D:\\Board & Design\\Lib\\MY_LIB.xlsx;', target.read_bytes())
        self.assertTrue(target.read_bytes().endswith(b'IMEX=1";\r\n'))

if __name__ == "__main__":
    unittest.main()
