#!/usr/bin/env python3
"""Read-only static validation of both Altium database catalogs.

Usage: python -m pip install openpyxl; python utils/validate_catalog.py
This is not ACE, Altium ERC/CAM, nor an electromagnetic or SPICE test.
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import sys
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
NO_DATASHEET = {"NT0001", "TP0001", "TP0002", "TP0003"}
PATH_FIELDS = ("Library Path", "Footprint Path", "Sim File")
PAIR_FIELDS = ("MPN", "Manufacturer", "Footprint Path", "Footprint Ref", "Sim File",
               "Sim Model Name", "Sim Netlist", "Sim Port Map")
FORMULA_ERROR = {"#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!", "#NULL!"}
failures, warnings = [], []

def local_path(value):
    """Recognize the repo-relative tail of existing Windows paths, not arbitrary paths."""
    val = str(value).replace("\\", "/")
    for first in ("Symbols/", "Footprints/", "Simulation/", "Datasheets/"):
        if val.startswith(first):
            return ROOT / val
        if "/" + first in val:
            return ROOT / val[val.index("/" + first) + 1:]
    return None

def read_catalog(stem):
    path = ROOT / (stem + ".xlsx")
    w = openpyxl.load_workbook(path, data_only=True, read_only=True)
    records, sheets, category = {}, {}, collections.Counter()
    for sheet in w:
        iterator = sheet.values
        headers = list(next(iterator))
        if not headers or headers[0] != "ID" or len(headers) != len(set(headers)):
            failures.append(f"{stem}: invalid or repeated headers in {sheet.title}")
        sheets[sheet.title] = set(headers)
        for nr, values in enumerate(iterator, 2):
            row = dict(zip(headers, values))
            ID = row.get("ID")
            if not ID:
                continue
            if ID in records:
                failures.append(f"{stem}: duplicate ID {ID}")
            records[ID] = row
            category[sheet.title] += 1
            for key, value in row.items():
                if isinstance(value, str) and value in FORMULA_ERROR:
                    failures.append(f"{stem}:{sheet.title}:{nr} {key} {value}")
            for key in ("CommentBase", "Description", "Library Ref", "Footprint Ref"):
                if not row.get(key):
                    failures.append(f"{stem}:{ID} missing {key}")
            for key in PATH_FIELDS:
                value = row.get(key)
                if value or key != "Sim File":
                    local = local_path(value) if value else None
                    if not local or not local.is_file():
                        failures.append(f"{stem}:{ID} unresolved {key} {value}")
            ds = row.get("Datasheet")
            if not ds and ID not in NO_DATASHEET:
                failures.append(f"{stem}:{ID} missing Datasheet")
            elif ds and str(ds).startswith(("https://", "http://")):
                warnings.append(f"{stem}:{ID} remote-only datasheet {ds}")
            elif ds:
                local = local_path(ds)
                if not local or not local.is_file():
                    failures.append(f"{stem}:{ID} unresolved datasheet {ds}")
                elif local.suffix.lower() == ".pdf":
                    with local.open("rb") as f:
                        if f.read(5) != b"%PDF-":
                            failures.append(f"{stem}:{ID} invalid PDF header {local}")
            if row.get("NotesFull") is not None:
                full = str(row["NotesFull"])
                chunks = [str(row.get(k) or "") for k in ("Notes", "Notes_2")]
                if "".join(chunks) != full or any(len(c)>240 for c in chunks):
                    failures.append(f"{stem}:{ID} Notes split does not reconstruct exactly")
    w.close()
    # DbLib is legacy ANSI for ESKD. IEC may be ASCII or ANSI.
    raw = (ROOT / (stem + ".DbLib")).read_bytes()
    try:
        ddl = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        ddl = raw.decode("cp1251")
    mapped = collections.Counter()
    for line in ddl.splitlines():
        if not line.startswith("Options=FieldName="):
            continue
        fields = {}
        for seg in line.removeprefix("Options=").split("|"):
            key, eq, value = seg.partition("=")
            if eq:
                fields[key] = value
        tab = fields.get("TableNameOnly", "").rstrip("$")
        key = fields.get("FieldNameOnly")
        if tab not in sheets or key not in sheets[tab]:
            failures.append(f"{stem}: DbLib refers to unknown field {tab}.{key}")
        mapped[(tab,key)] += 1
        if key == "Description" and fields.get("ParameterName") != "[Description]":
            failures.append(f"{stem}: {tab}.Description mapping is not intrinsic")
    for (tab,key), n in mapped.items():
        if n>1:
            failures.append(f"{stem}: duplicate mapping {tab}.{key} ({n})")
    return records, category

a, ac = read_catalog("MY_LIB")
b, bc = read_catalog("MY_LIB_IEC")
if set(a) != set(b):
    failures.append("ESKD and IEC ID sets differ")
for ID in set(a) & set(b):
    for k in PAIR_FIELDS:
        if a[ID].get(k) != b[ID].get(k):
            failures.append(f"{ID}: physical/electrical reference differs: {k}")
result = {"catalog_rows": {"ESKD": len(a), "IEC": len(b)},
          "spice_linked": {"ESKD": sum(bool(r.get("Sim File")) for r in a.values()),
                           "IEC": sum(bool(r.get("Sim File")) for r in b.values())},
          "failures": failures, "warnings": warnings}
print(json.dumps(result, ensure_ascii=False, indent=2))
sys.exit(1 if failures else 0)
