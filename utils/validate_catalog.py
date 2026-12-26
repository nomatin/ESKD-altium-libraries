#!/usr/bin/env python3
"""Read-only pre-release validation, not a replacement for ACE or native Altium."""
import argparse
import collections
import functools
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import sys

import olefile
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
NO_DATASHEET = {"NT0001", "TP0001", "TP0002", "TP0003"}
PATH_FIELDS = {"Library Path": "Symbols", "Footprint Path": "Footprints",
               "Sim File": "Simulation"}
PAIR_FIELDS = ("MPN", "Manufacturer", "Footprint Path", "Footprint Ref", "Sim File",
               "Sim Model Name", "Sim Netlist", "Sim Port Map", "Sim Kind",
               "Sim SubKind", "Sim Spice Prefix")
INTRINSIC = {"Description", "Library Ref", "Library Path", "Footprint Ref",
             "Footprint Path", "Sim Model Name", "Sim Description", "Sim Kind",
             "Sim SubKind", "Sim Netlist", "Sim Spice Prefix", "Sim Port Map", "Sim File"}
REQUIRED = {"ID", "Comment", "CommentBase", "Description", "Library Ref",
            "Library Path", "Footprint Ref", "Footprint Path"}
SIM_FIELDS = {"Sim File", "Sim Model Name", "Sim Netlist", "Sim Port Map",
              "Sim Kind", "Sim SubKind", "Sim Spice Prefix"}
FORMULA_ERROR = {"#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!", "#NULL!",
                 "#SPILL!", "#CALC!"}


def local_path(root, value, folder, *, legacy_datasheet=False):
    """Resolve only paths inside the expected repo folder.

    Windows absolute datasheet paths are historically stored in this catalog.
    Their local tail is inspected, not the user's former absolute location.
    Libraries and models must have actual relative paths.
    """
    raw = str(value).replace("\\", "/")
    original = PurePosixPath(raw)
    if ".." in original.parts:
        return None
    if legacy_datasheet and not raw.startswith(folder + "/"):
        # A Windows installation may itself contain a directory named Datasheets.
        # Resolve all plausible relative tails, accept only one existing target.
        tails = [PurePosixPath(*original.parts[i:]) for i, part in enumerate(original.parts)
                 if part == folder]
    else:
        tails = [original]
    within = (root / folder).resolve()
    if not within.is_relative_to(root.resolve()):
        return None
    candidates = []
    for p in tails:
        if p.is_absolute() or not p.parts or p.parts[0] != folder:
            continue
        local = (root / p).resolve()
        if local.is_relative_to(within):
            candidates.append(local)
    existing = {p for p in candidates if p.is_file()}
    if len(existing) == 1:
        return next(iter(existing))
    return candidates[0] if not existing and len(candidates) == 1 else None


@functools.lru_cache(maxsize=None)
def ole_names(path, kind):
    """Read actual reference names, not OLE section names (may be truncated)."""
    names = []
    with olefile.OleFileIO(path) as doc:
        for stream in doc.listdir():
            if len(stream) != 2 or stream[1] != "Data" or stream[0] in {"Library", "FileVersionInfo"}:
                continue
            with doc.openstream(stream) as f:
                size = int.from_bytes(f.read(4), "little")
                if kind == "Library Path":
                    size &= 0xFFFFFF
                    if not 0 < size <= 1_000_000:
                        raise ValueError(f"invalid schematic record size: {stream}")
                    raw = f.read(size)
                    match = re.search(rb"\|LibReference=([^|\0]+)", raw, re.I)
                    if match:
                        names.append(record_text(match[1]))
                else:
                    if not 1 < size <= 256:
                        raise ValueError(f"invalid footprint name record: {stream}")
                    raw = f.read(size)
                    if len(raw) != size or raw[0] != size - 1:
                        raise ValueError(f"invalid footprint Pascal string: {stream}")
                    names.append(raw[1:].decode("cp1251"))
    if not names or len(names) != len(set(names)):
        raise ValueError("empty or duplicate binary references")
    return frozenset(names)


def record_text(raw):
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1251")


@functools.lru_cache(maxsize=None)
def schematic_pins(path):
    """Physical pin designators in the Normal display mode of SchLib symbols.

    Binary SchLib record framing uses a 24-bit payload size with the record
    kind in the top byte. Pin records are kind 1 with record ID 2. Use the
    actual designator Pascal string, not name or decorative text.
    """
    refs = {}
    with olefile.OleFileIO(path) as doc:
        for stream in doc.listdir():
            if len(stream) != 2 or stream[1] != "Data" or stream[0] in {"Library", "FileVersionInfo", "Storage"}:
                continue
            with doc.openstream(stream) as f:
                data = f.read()
            pos, name, pins = 0, None, set()
            while pos < len(data):
                if pos + 4 > len(data):
                    raise ValueError(f"truncated schematic framing: {stream}")
                word = int.from_bytes(data[pos:pos+4], "little")
                length, kind = word & 0xFFFFFF, word >> 24
                start = pos + 4
                pos = start + length
                if pos > len(data) or length == 0:
                    raise ValueError(f"truncated or empty schematic record: {stream}")
                raw = data[start:pos]
                if kind == 0:
                    fields = dict(item.split(b"=", 1) for item in raw.split(b"|") if b"=" in item)
                    if fields.get(b"RECORD") == b"1" and b"LibReference" in fields and name is None:
                        name = record_text(fields[b"LibReference"].rstrip(b"\0"))
                    elif fields.get(b"RECORD") == b"2":
                        if fields.get(b"OwnerPartDisplayMode", b"0") == b"0" and b"Designator" in fields:
                            pins.add(record_text(fields[b"Designator"].rstrip(b"\0")))
                elif kind == 1 and raw[0] == 2:
                    if len(raw) < 14:
                        raise ValueError(f"short pin record: {stream}")
                    if raw[7] != 0:
                        continue
                    # Description Pascal string then formal/electrical/flags,
                    # length/x/y (2 bytes each), color (4 bytes), name, designator.
                    cursor = 12
                    def pascal():
                        nonlocal cursor
                        if cursor >= len(raw):
                            raise ValueError(f"truncated pin text: {stream}")
                        size = raw[cursor]
                        cursor += 1
                        if cursor + size > len(raw):
                            raise ValueError(f"truncated pin string: {stream}")
                        value = raw[cursor:cursor+size]
                        cursor += size
                        return value
                    pascal()
                    cursor += 13
                    pascal()
                    pin = record_text(pascal())
                    if not pin:
                        raise ValueError(f"empty pin designator: {stream}")
                    pins.add(pin)
            if name:
                refs[name] = frozenset(pins)
    return refs


@functools.lru_cache(maxsize=None)
def subcircuits(path):
    statements = []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("+") and statements:
            statements[-1] += " " + stripped[1:].strip()
        elif stripped and not stripped.startswith("*"):
            statements.append(stripped)
    models = {}
    for statement in statements:
        tokens = statement.split()
        if tokens[0].lower() != ".subckt" or len(tokens) < 3:
            continue
        name = tokens[1].lower()
        ports = []
        for token in tokens[2:]:
            if token.lower() == "params:" or "=" in token or token.startswith(("$", ";")):
                break
            ports.append(token)
        if name in models:
            raise ValueError(f"duplicate .SUBCKT {name}")
        models[name] = ports
    return models


def sim_errors(row, model_path):
    issues = []
    if not row.get("Sim File"):
        if any(row.get(k) is not None and row[k] != "" for k in SIM_FIELDS - {"Sim File"}):
            issues.append("orphaned SPICE metadata without Sim File")
        return issues
    if missing := sorted(k for k in SIM_FIELDS if not row.get(k)):
        return [f"incomplete SPICE metadata: {missing}"]
    if (row["Sim Kind"], row["Sim SubKind"], row["Sim Spice Prefix"]) != (
            "General", "Spice Subcircuit", "X"):
        issues.append("unexpected SPICE kind/prefix")
    if not model_path or not model_path.is_file():
        return issues  # path failure is reported separately
    try:
        ports = subcircuits(model_path).get(str(row["Sim Model Name"]).lower())
    except (OSError, ValueError) as e:
        return issues + [f"cannot index SPICE models: {e}"]
    if ports is None:
        return issues + ["Sim Model Name absent from model file"]
    map_text = str(row["Sim Port Map"])
    pairs = re.findall(r"\(([^:(),]+):(\d+)\)", map_text)
    expected = list(range(1, len(ports) + 1))
    if (",".join(f"({a}:{b})" for a, b in pairs) != map_text
            or sorted(int(b) for _, b in pairs) != expected
            or len({a for a, _ in pairs}) != len(ports)):
        issues.append("Sim Port Map does not map each subcircuit port exactly once")
    netlist = str(row["Sim Netlist"])
    tokens = netlist.split()
    if (not tokens or tokens[0] != "@DESIGNATOR" or tokens.count("@DESIGNATOR") != 1
            or tokens.count("@MODEL") != 1
            or tokens[1:len(ports)+1] != [f"%{i}" for i in expected]
            or len(tokens) <= len(ports)+1 or tokens[len(ports)+1] != "@MODEL"):
        issues.append("Sim Netlist missing or misordered mandatory instance tokens")
    if [int(n) for n in re.findall(r"%(\d+)", netlist)] != expected:
        issues.append("Sim Netlist does not reference ports in subcircuit order")
    for macro in re.findall(r"@([A-Za-z_][A-Za-z0-9_]*)", netlist):
        if macro in {"DESIGNATOR", "MODEL"}:
            continue
        name = "Value" if macro == "VALUE" else macro
        if row.get(name) is None or row.get(name) == "":
            issues.append(f"SPICE netlist macro @{macro} has no cached parameter")
    return issues


def mapping_errors(ddl, sheets, stem):
    issues = []
    tables, mapped = collections.Counter(), collections.Counter()
    current_section = {}
    sections = []
    for line in ddl.splitlines():
        if line.startswith("[") and line.endswith("]"):
            current_section = {"section": line[1:-1]}
            sections.append(current_section)
        elif "=" in line:
            key, _, val = line.partition("=")
            if key in current_section:
                issues.append(f"repeated DbLib property {key} in {current_section.get('section')}")
            current_section[key] = val
    links = [section for section in sections if section["section"] == "DatabaseLinks"]
    if len(links) != 1:
        issues.append("expected exactly one DatabaseLinks section")
    else:
        con = links[0].get("ConnectionString", "")
        datasources = re.findall(r"(?:^|;)Data Source=([^;]+)", con, re.I)
        if (len(datasources) != 1 or PureWindowsPath(datasources[0].strip().strip('"')).name.casefold() !=
                (stem + ".xlsx").casefold()):
            issues.append("DbLib ConnectionString must point to its matching workbook")
        if not re.search(r"(?:^|;)Provider=Microsoft\.ACE\.OLEDB\.(?:12|16)\.0(?:;|$)", con, re.I):
            issues.append("DbLib ConnectionString must use the configured ACE provider")
        if not re.search(r'Extended Properties="Excel 12\.0 Xml;HDR=YES;IMEX=1"', con, re.I):
            issues.append("DbLib ConnectionString Excel/IMEX settings differ from qualified profile")
    for section in sections:
        if re.fullmatch(r"Table\d+", section["section"]):
            raw_table = section.get("TableName", "")
            tab = raw_table.removesuffix("$")
            tables[tab] += 1
            if tab not in sheets or not raw_table.endswith("$"):
                issues.append(f"unknown DbLib table {raw_table}")
            if section.get("Enabled") != "True":
                issues.append(f"DbLib table disabled: {tab}")
        elif re.fullmatch(r"FieldMap\d+", section["section"]):
            fields = dict(seg.split("=", 1) for seg in section.get("Options", "").split("|")
                          if "=" in seg)
            raw_table = fields.get("TableNameOnly", "")
            tab = raw_table.removesuffix("$")
            key = fields.get("FieldNameOnly")
            if tab not in sheets or key not in sheets[tab]:
                issues.append(f"DbLib refers to unknown field {tab}.{key}")
            if fields.get("FieldName") != f"{raw_table}.{key}":
                issues.append(f"DbLib inconsistent field name {tab}.{key}")
            mapped[tab, key] += 1
            if key in INTRINSIC and fields.get("ParameterName") != f"[{key}]":
                issues.append(f"{tab}.{key} mapping is not intrinsic")
            if key == "ID" and fields.get("FieldType") != "0":
                issues.append(f"{tab}.ID is not the key")
    for tab, cols in sheets.items():
        if tables[tab] != 1:
            issues.append(f"{tab}: expected exactly one enabled table")
        for key in REQUIRED | (SIM_FIELDS if "Sim File" in cols else set()):
            if mapped[tab, key] != 1:
                issues.append(f"{tab}.{key}: expected one field mapping")
    for (tab, key), n in mapped.items():
        if n > 1:
            issues.append(f"duplicate mapping {tab}.{key} ({n})")
    return issues


def read_catalog(root, stem, failures, warnings):
    path = root / (stem + ".xlsx")
    w = openpyxl.load_workbook(path, data_only=True, read_only=True)
    formulas = openpyxl.load_workbook(path, data_only=False, read_only=True)
    records, sheets, category = {}, {}, collections.Counter()
    try:
        for sheet in w:
            iterator = sheet.iter_rows()
            source = formulas[sheet.title].iter_rows()
            headers = [x.value for x in next(iterator)]
            next(source)
            if (not headers or headers[0] != "ID" or None in headers
                    or len(headers) != len(set(headers))):
                failures.append(f"{stem}: invalid or repeated headers in {sheet.title}")
            if missing := REQUIRED - set(headers):
                failures.append(f"{stem}:{sheet.title} missing required columns {sorted(missing)}")
            sheets[sheet.title] = set(headers)
            for nr, (cells, raw_cells) in enumerate(zip(iterator, source, strict=True), 2):
                row = dict(zip(headers, (c.value for c in cells)))
                id_ = row.get("ID")
                if not id_:
                    if any(c.value is not None for c in cells) or any(c.value is not None for c in raw_cells):
                        failures.append(f"{stem}:{sheet.title}:{nr} populated row without ID")
                    continue
                label = f"{stem}:{id_}"
                if id_ in records:
                    failures.append(f"{label} duplicate ID")
                records[id_] = row
                category[sheet.title] += 1
                for key, cell, raw_cell in zip(headers, cells, raw_cells):
                    if cell.data_type == "e" or (isinstance(cell.value, str) and cell.value in FORMULA_ERROR):
                        failures.append(f"{label} {key} {cell.value}")
                    if raw_cell.data_type == "f" and cell.value is None and key not in {"Notes", "Notes_2"}:
                        failures.append(f"{label} uncached formula {key}")
                for key in REQUIRED:
                    if not row.get(key):
                        failures.append(f"{label} missing {key}")
                if id_ not in NO_DATASHEET and not (row.get("MPN") and row.get("Manufacturer")):
                    failures.append(f"{label} missing MPN or Manufacturer")
                paths = {}
                for key, folder in PATH_FIELDS.items():
                    value = row.get(key)
                    if value or key != "Sim File":
                        local = local_path(root, value, folder) if value else None
                        paths[key] = local
                        if not local or not local.is_file():
                            failures.append(f"{label} unresolved {key} {value}")
                        elif key != "Sim File":
                            ref = row.get(key.removesuffix(" Path") + " Ref")
                            try:
                                if ref not in ole_names(local, key):
                                    failures.append(f"{label} binary reference not found: {ref} in {value}")
                            except (OSError, ValueError) as e:
                                failures.append(f"{label} binary reference index failed: {e}")
                failures.extend(f"{label} {issue}" for issue in sim_errors(row, paths.get("Sim File")))
                if row.get("Sim Port Map") and paths.get("Library Path") and paths["Library Path"].is_file():
                    try:
                        actual_pins = schematic_pins(paths["Library Path"]).get(row.get("Library Ref"), frozenset())
                        mapped_pins = {a for a, _ in re.findall(r"\(([^:(),]+):(\d+)\)", str(row["Sim Port Map"]))}
                        if extra := mapped_pins - actual_pins:
                            failures.append(f"{label} Sim Port Map refers to nonexistent symbol pins: {sorted(extra)}")
                    except (OSError, ValueError, IndexError) as e:
                        failures.append(f"{label} symbol pin index failed: {e}")
                ds = row.get("Datasheet")
                if not ds and id_ not in NO_DATASHEET:
                    failures.append(f"{label} missing Datasheet")
                elif ds and str(ds).startswith(("https://", "http://")):
                    warnings.append(f"{label} remote-only datasheet {ds}")
                elif ds:
                    local = local_path(root, ds, "Datasheets", legacy_datasheet=True)
                    if not local or not local.is_file():
                        failures.append(f"{label} unresolved datasheet {ds}")
                    elif local.suffix.lower() == ".pdf":
                        with local.open("rb") as f:
                            if f.read(5) != b"%PDF-":
                                failures.append(f"{label} invalid PDF header {local}")
                for key in ("ComponentLink1URL", "HelpURL"):
                    value = row.get(key)
                    if value and not str(value).startswith(("https://", "http://")):
                        local = local_path(root, value, "Datasheets", legacy_datasheet=True)
                        if not local or not local.is_file():
                            failures.append(f"{label} unresolved {key} {value}")
                if "NotesFull" in row:
                    full = str(row["NotesFull"] or "")
                    chunks = [str(row.get(k) or "") for k in ("Notes", "Notes_2")]
                    if "".join(chunks) != full or any(len(c) > 240 for c in chunks):
                        failures.append(f"{label} Notes split does not reconstruct exactly")
    finally:
        w.close()
        formulas.close()
    raw = (root / (stem + ".DbLib")).read_bytes()
    try:
        ddl = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        ddl = raw.decode("cp1251")
    failures.extend(f"{stem}: {issue}" for issue in mapping_errors(ddl, sheets, stem))
    return records, category


def validate(root):
    failures, warnings = [], []
    ole_names.cache_clear()
    schematic_pins.cache_clear()
    subcircuits.cache_clear()
    a, _ = read_catalog(root, "MY_LIB", failures, warnings)
    b, _ = read_catalog(root, "MY_LIB_IEC", failures, warnings)
    if set(a) != set(b):
        failures.append("ESKD and IEC ID sets differ")
    for id_ in sorted(set(a) & set(b)):
        for key in PAIR_FIELDS:
            if a[id_].get(key) != b[id_].get(key):
                failures.append(f"{id_}: physical/electrical reference differs: {key}")
        macros = set(re.findall(r"@([A-Za-z_][A-Za-z0-9_]*)", str(a[id_].get("Sim Netlist") or "")))
        for macro in sorted(macros - {"DESIGNATOR", "MODEL"}):
            key = "Value" if macro == "VALUE" else macro
            if a[id_].get(key) != b[id_].get(key):
                failures.append(f"{id_}: SPICE macro @{macro} values differ between catalogs")
    return {"catalog_rows": {"ESKD": len(a), "IEC": len(b)},
            "spice_linked": {"ESKD": sum(bool(r.get("Sim File")) for r in a.values()),
                             "IEC": sum(bool(r.get("Sim File")) for r in b.values())},
            "failures": failures, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository checkout to inspect")
    args = parser.parse_args()
    result = validate(args.root.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
