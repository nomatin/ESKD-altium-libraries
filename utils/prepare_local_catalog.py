#!/usr/bin/env python3
"""Prepare relocated DbLib/XLSX copies, preserving formula caches and original files.

Run against a clean clone. The output files belong next to the library folders on
the target Windows computer. No registry, Excel UI, or Altium modifications.
"""
import argparse
import hashlib
from itertools import zip_longest
import json
from pathlib import Path, PureWindowsPath
import re
import tempfile
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
import zipfile

import openpyxl

from validate_catalog import local_path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {"Datasheet", "ComponentLink1URL", "HelpURL"}
STEMS = ("MY_LIB", "MY_LIB_IEC")


def target_path(value):
    p = PureWindowsPath(value)
    if not p.is_absolute() or ".." in p.parts or any(c in value for c in ';"\r\n\0'):
        raise ValueError("use an absolute Windows path without semicolon, quote or parent segments")
    for part in p.parts[1:]:
        if (part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()
                or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in part)):
            raise ValueError(f"invalid or reserved Windows path segment: {part}")
    return p


def new_value(root, windows_root, field, value):
    if field not in FIELDS or not isinstance(value, str) or not value:
        return value
    if value.startswith(("https://", "http://")):
        return value
    path = local_path(root, value, "Datasheets", legacy_datasheet=True)
    if not path or not path.is_file():
        raise ValueError(f"{field}: local datasheet link cannot be resolved: {value}")
    return str(windows_root / PureWindowsPath(path.relative_to(root).as_posix()))


def read_changes(root, windows_root, source):
    changed = {}
    counts = dict.fromkeys(sorted(FIELDS), 0)
    w = openpyxl.load_workbook(source, read_only=True, data_only=True)
    try:
        for sheet in w:
            values = sheet.values
            headers = next(values)
            for row in values:
                for k, v in zip(headers, row):
                    new = new_value(root, windows_root, k, v)
                    if new != v:
                        changed[v] = new
                        counts[k] += 1
    finally:
        w.close()
    return changed, counts


def copy_rebased_xlsx(root, windows_root, source, target):
    changes, counts = read_changes(root, windows_root, source)
    encoded = {escape(old).encode(): escape(new).encode() for old, new in changes.items()}
    rx = re.compile(b"(?<=>)(?:" + b"|".join(re.escape(v) for v in encoded) + b")(?=<)") if encoded else None
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "x") as dst:
        if any("signature" in name.lower() for name in src.namelist()):
            raise ValueError("refusing to alter signed XLSX")
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename.endswith(".rels"):
                for rel in ET.fromstring(data):
                    if (rel.get("Type", "").endswith("/hyperlink")
                            and rel.get("TargetMode") == "External"
                            and not rel.get("Target", "").startswith(("http://", "https://", "mailto:"))):
                        raise ValueError(f"unhandled non-web external hyperlink in {info.filename}")
            if rx and (info.filename == "xl/sharedStrings.xml" or
                       re.fullmatch(r"xl/worksheets/sheet\d+\.xml", info.filename)):
                data = rx.sub(lambda m: encoded[m.group()], data)
            dst.writestr(info, data)
    # Check every cached value AND every formula. Unrelated XML text must not
    # have changed any cell; target link cells must have exactly the desired path.
    for data_only in (True, False):
        before = openpyxl.load_workbook(source, read_only=True, data_only=data_only)
        after = openpyxl.load_workbook(target, read_only=True, data_only=data_only)
        try:
            if before.sheetnames != after.sheetnames:
                raise ValueError("sheet list changed")
            for a, b in zip(before, after, strict=True):
                it_a, it_b = a.values, b.values
                headers = next(it_a)
                if headers != next(it_b):
                    raise ValueError("header changed")
                for nr, (ra, rb) in enumerate(zip(it_a, it_b, strict=True), 2):
                    if len(ra) != len(rb):
                        raise ValueError(f"row shape changed {a.title}:{nr}")
                    for key, va, vb in zip_longest(headers, ra, rb):
                        expected = new_value(root, windows_root, key, va)
                        if vb != expected:
                            raise ValueError(f"rebased value mismatch {a.title}:{nr}:{key}")
        finally:
            before.close()
            after.close()
    return counts


def copy_rebased_dblib(windows_root, source, target, stem):
    data = source.read_bytes()
    try:
        decoded = data.decode("utf-8-sig")
        codec = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    except UnicodeDecodeError:
        decoded = data.decode("cp1251")
        codec = "cp1251"
    rx = re.compile(r"(?m)^(ConnectionString=.+?Data Source=)[^;\r\n]+(?=;)")
    new, count = rx.subn(lambda m: m[1] + str(windows_root / (stem + ".xlsx")), decoded)
    if count != 1:
        raise ValueError(f"expected exactly one Data Source in {source.name}")
    # Legacy code page cannot represent all Windows paths; fail instead of corrupting.
    target.write_bytes(new.encode(codec))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root, windows_root, output):
    root, output = root.resolve(), output.resolve()
    windows_root = target_path(str(windows_root))
    if output.exists():
        raise FileExistsError("output must not exist; original or prior output will not be overwritten")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="catalog-prep-", dir=output.parent) as temp:
        stage = Path(temp) / "prepared"
        stage.mkdir()
        report = {"windows_root": str(windows_root), "workbooks": {}, "files": {}}
        for stem in STEMS:
            source = root / (stem + ".xlsx")
            report["workbooks"][stem] = copy_rebased_xlsx(root, windows_root, source, stage / source.name)
            source = root / (stem + ".DbLib")
            copy_rebased_dblib(windows_root, source, stage / source.name, stem)
        for dest in sorted(stage.iterdir()):
            report["files"][dest.name] = {"original_sha256": sha(root / dest.name), "prepared_sha256": sha(dest)}
        (stage / "relocation-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--windows-root", required=True, help=r"actual installation, e.g. D:\Altium\MY_LIB")
    p.add_argument("--output", type=Path, required=True, help="new directory for candidate copies")
    args = p.parse_args()
    print(json.dumps(prepare(args.root, args.windows_root, args.output), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
