#!/usr/bin/env python3
"""Build a static, deterministic catalog from both Altium Excel/DbLib editions.

Exact binary references and workbook integrity are checked using the library's
own release validator. No network access, Git write, Office or Altium required.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote, urlsplit

import openpyxl

from schema import asset_id, canonical_library

SCHEMA_VERSION = 1
# Presentation order only. All other non-empty workbook sheets are included too.
KNOWN_CATEGORIES = {
    "Резисторы": "resistors", "Конденсаторы": "capacitors",
    "Индуктивности": "inductors", "Ферриты": "ferrites",
    "Кварцевые резонаторы": "crystals", "Диоды": "diodes",
    "Светодиоды": "leds", "Транзисторы": "transistors",
    "Микросхемы": "ics", "Модули": "modules", "Переключатели": "switches",
    "Тестовые точки": "test-points", "Специальные символы": "special-symbols",
    "Разъёмы": "connectors",
}
SUMMARY_PARAMS = ("Tolerance", "Voltage", "Power", "Dielectric", "Family", "Series",
                  "ContactCount", "FrequencyMHz", "DiameterMm", "RatedCurrentA",
                  "ChannelType", "InductanceuH", "Color", "CapacitanceNominalF",
                  "ZenerVoltageNominalV", "OperatingTemperatureMin", "OperatingTemperatureMax")
SOURCE_SCOPE = ("MY_LIB.xlsx", "MY_LIB_IEC.xlsx", "MY_LIB.DbLib",
                "MY_LIB_IEC.DbLib", "Symbols", "Footprints", "Datasheets", "Simulation", "3D")
# Deliberately limited to fields not explicitly present in source. Rules select a
# family by MPN/packaging, NEVER by catalog ID or a pre-rendered card list.
FAMILY_PATTERNS = {
    "resistors": (r"^(RC|WSK\d{4})",),
    "capacitors": (r"^(CC)\d",),
    "ics": (r"^(LDK\d{3}|CP2102N|USBLC6|ISOW\d+|CDSOT23-SM712|74HC1G08|TLV755|ADUM3160|MCP3911|STM32G0B1)",),
    "switches": (r"^(DS\d+)",),
    "connectors": (r"^(DS\d+|(?:XT|MR)\d+)",),
}
PRIVATE_PATH = re.compile(r"(?:(?<![\w])[a-zA-Z]:[\\/]|\\\\[^\\/\s]+[\\/]|(?:^|[\s(])/(?:home|Users|workspace|tmp|private|root|mnt)/|file://)", re.I)
SENSITIVE_QUERY = re.compile(r"(?:^|&)(?:access_token|auth_token|token|key|api_key|signature|x-amz-credential|x-amz-signature|x-goog-signature)=", re.I)


class CatalogError(ValueError):
    pass


def digest(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()[:16]


def natural(s):
    return tuple((1, int(x)) if x.isdigit() else (0, x.casefold()) for x in re.split(r"(\d+)", str(s)))


def category_id(name: str) -> str:
    return KNOWN_CATEGORIES.get(name, "section-" + digest(name))


def family_name(category, row):
    maker = str(row.get("Manufacturer") or "").strip()
    mpn = str(row.get("MPN") or "").strip()
    sym = str(row["Library Ref"])
    family = next((str(row[x]).strip() for x in ("Series", "Family") if row.get(x)), "")
    if not family:
        for pat in FAMILY_PATTERNS.get(category, ()):
            if match := re.search(pat, mpn, re.I):
                family = match.group(1).upper()
                break
    if not family and category == "connectors" and maker.upper() == "JST":
        if match := re.search(r"-(PH|XH)(?:-|$)", mpn, re.I):
            family = match[1]
    if not family and category == "connectors" and maker.upper() == "GCT" and mpn.upper().startswith("USB") and "USB TYPE-C" in str(row.get("Package") or "").upper():
        # This is a package variant grouping, not a fictional manufacturer series.
        pkg = str(row.get("Package") or "").casefold()
        qualifier = next((name for token, name in (("ip67", "IP67"), ("mid-mount", "mid-mount SMT"), ("flag", "flag SMT"), ("вертикаль", "вертикальные SMT"), ("tht", "THT"), ("smt", "SMT")) if token in pkg), "")
        family = "USB Type-C" + (" · " + qualifier if qualifier else "")
    if not family:
        # Without evidence of series membership, use the actual part name. A new
        # component must never quietly join an unrelated inferred family.
        family = mpn or sym
    return f"{maker} {family}".strip() if maker and not family.casefold().startswith(maker.casefold() + " ") else family


def safe_url(value):
    s = str(value).strip()
    try:
        p = urlsplit(s)
        if (p.scheme.lower() not in ("https", "http") or not p.hostname or p.username is not None
                or p.password is not None or any(ord(c) < 33 for c in s)
                or "\\" in s or SENSITIVE_QUERY.search(p.query)):
            raise ValueError
        _ = p.port
    except (ValueError, UnicodeError) as exc:
        raise CatalogError("Unsafe or unsupported external URL") from exc
    return s


def clean_local(root: Path, value, folder):
    parts = PurePosixPath(str(value).strip().replace("\\", "/")).parts
    if ".." in parts or not parts:
        raise CatalogError(f"Unsafe {folder} path")
    base = (root / folder).resolve()
    if not base.is_relative_to(root):
        raise CatalogError(f"{folder} escapes source root")
    choices = set()
    for i, p in enumerate(parts):
        if p.casefold() != folder.casefold():
            continue
        target = root.joinpath(folder, *parts[i + 1:]).resolve()
        if target.is_relative_to(base) and target.is_file():
            choices.add(target)
    if len(choices) != 1:
        raise CatalogError(f"Missing/ambiguous {folder} path")
    return choices.pop().relative_to(root).as_posix()


def clean_params(row, canonicalize):
    out = {}
    for key, value in row.items():
        if value is None or value == "":
            continue
        if key in {"Footprint Path", "Library Path"}:
            value = canonical_library(value, "footprint" if key == "Footprint Path" else "symbol")
        elif key == "Sim File":
            value = canonicalize(str(value), "Simulation")
        elif key == "Datasheet" or key == "HelpURL" or re.fullmatch(r"ComponentLink\d+URL", key):
            value = str(value).strip()
            value = safe_url(value) if re.match(r"^https?://", value, re.I) else canonicalize(value, "Datasheets")
        if isinstance(value, str) and PRIVATE_PATH.search(value):
            raise CatalogError(f"Unexpected local path in {key}, ID={row.get('ID')}")
        if isinstance(value, float) and not math.isfinite(value):
            raise CatalogError(f"Non-finite {key}, ID={row.get('ID')}")
        if not isinstance(value, (str, bool, int, float)):
            raise CatalogError(f"Unsupported field type: {key}")
        out[key] = value
    return out


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, stderr=subprocess.PIPE).strip()


def metadata(root, commit=None, github_repo=None):
    commit = commit or os.environ.get("CATALOG_SOURCE_COMMIT")
    if commit is not None and not re.fullmatch(r"[a-fA-F0-9]{7,64}", commit):
        raise CatalogError("Use a source commit hash, not a moving branch/tag")
    # Local preview commits touching only the website must not become broken
    # raw-GitHub source URLs. Pin the latest commit actually changing the library.
    if not commit:
        # Prefer an actual remote snapshot when it describes the checked-out
        # library tree. Site-only local commits are never claimed as published.
        # In Actions the workflow passes its exact checked-out SHA explicitly.
        candidates = git(root, "for-each-ref", "--format=%(objectname)", "--sort=-committerdate", "refs/remotes").splitlines()
        for candidate in dict.fromkeys(candidates):
            ancestor = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", candidate, "HEAD"]).returncode == 0
            same = subprocess.run(["git", "-C", str(root), "diff", "--quiet", candidate, "HEAD", "--", *SOURCE_SCOPE]).returncode == 0
            if ancestor and same:
                commit = candidate
                break
        if not commit:
            commit = git(root, "log", "-1", "--format=%H", "--", *SOURCE_SCOPE)
    commit = git(root, "rev-parse", "--verify", commit + "^{commit}")
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit):
        raise CatalogError("Missing or invalid source commit")
    if subprocess.run(["git", "-C", str(root), "diff", "--quiet", commit, "--", *SOURCE_SCOPE], check=False).returncode:
        raise CatalogError("Source files differ from pinned commit; commit them locally or select matching checkout")
    if git(root, "ls-files", "--others", "--exclude-standard", "--", *SOURCE_SCOPE):
        raise CatalogError("Untracked files in library source directories; cannot make honest source links")
    if not github_repo:
        remote = git(root, "remote", "get-url", "origin")
        m = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?", remote)
        if not m:
            raise CatalogError("Non-GitHub remote: supply --github-repo owner/repo for commit links")
        github_repo = m[1]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", github_repo) or ".." in github_repo:
        raise CatalogError("Invalid GitHub owner/repository")
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", git(root, "show", "-s", "--format=%ct", commit)))
    date = datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    data_commit = git(root, "log", "-1", "--format=%H", commit, "--", *SOURCE_SCOPE)
    return {"commit": commit, "sourceDataCommit": data_commit, "generatedAt": date, "timestampBasis": "SOURCE_DATE_EPOCH" if "SOURCE_DATE_EPOCH" in os.environ else "source commit",
            "repository": github_repo, "sourceBaseUrl": f"https://github.com/{github_repo}/blob/{commit}/"}


def coords(root, stem):
    wb = openpyxl.load_workbook(root / f"{stem}.xlsx", read_only=True, data_only=True)
    locs = {}
    try:
        for ws in wb:
            for n, (value,) in enumerate(ws.iter_rows(min_row=2, max_col=1, values_only=True), 2):
                if value is not None and value != "":
                    if not isinstance(value, str) or value != value.strip() or value in locs:
                        raise CatalogError(f"Duplicate/invalid ID in {stem} at {ws.title}:{n}")
                    locs[value] = (ws.title, n)
    finally:
        wb.close()
    return locs


def read_sources(root):
    # Reuse the repository validator, including actual SchLib/PcbLib, ACE
    # schema, workbook formula caches and .SUBCKT/pin mapping checks.
    validator_path = root / "utils" / "validate_catalog.py"
    spec = importlib.util.spec_from_file_location("catalog_source_validation", validator_path)
    if not spec or not spec.loader:
        raise CatalogError("Source validator is unavailable")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    failures, warnings = [], []
    db, loc = [], []
    for stem in ("MY_LIB", "MY_LIB_IEC"):
        records, _ = mod.read_catalog(root, stem, failures, warnings)
        db.append(records)
        loc.append(coords(root, stem))
    if failures:
        # A validator error can contain a developer's former absolute local path.
        # Fail visibly but never copy the validator's raw messages into public assets.
        first = failures[0]
        if PRIVATE_PATH.search(first):
            first = "invalid private/local source path (see local source validator)"
        raise CatalogError(f"{len(failures)} source validation issue(s): {first}")
    if set(db[0]) != set(db[1]) or any(set(d) != set(l) for d, l in zip(db, loc)):
        raise CatalogError("ID set mismatch between ESKD, IEC or workbook coordinates")
    for ident, a in db[0].items():
        b = db[1][ident]
        for k in mod.PAIR_FIELDS:
            if a.get(k) != b.get(k):
                raise CatalogError(f"ESKD/IEC physical reference mismatch: {ident}, {k}")
        for macro in re.findall(r"@([A-Za-z_][A-Za-z0-9_]*)", str(a.get("Sim Netlist") or "")):
            k = "Value" if macro == "VALUE" else macro
            if macro not in {"DESIGNATOR", "MODEL"} and a.get(k) != b.get(k):
                raise CatalogError(f"ESKD/IEC SPICE parameter mismatch: {ident}, {k}")
    return db, loc


def assemble(db, loc, build, canonicalize):
    e_records, i_records = db
    if set(e_records) != set(i_records):
        raise CatalogError("Paired workbook ID set mismatch")
    entries, cards, categories, details = [], {}, {}, defaultdict(dict)
    known_order = {s: n for n, s in enumerate(KNOWN_CATEGORIES)}
    sheet_to_iec, iec_to_sheet = {}, {}
    footprints, symbols, spiced, datasheets, external_only, none = set(), set(), 0, set(), 0, 0
    base = build["sourceBaseUrl"]
    category_meta, family_keys, card_keys = {}, {}, {}
    for ident in sorted(e_records, key=natural):
        src, alt = e_records[ident], i_records[ident]
        sheet, en = loc[0][ident]
        iec_sheet, ien = loc[1][ident]
        if (sheet_to_iec.setdefault(sheet, iec_sheet) != iec_sheet
                or iec_to_sheet.setdefault(iec_sheet, sheet) != sheet):
            raise CatalogError(f"ESKD/IEC category mismatch for {ident}")
        cat_id = category_id(sheet)
        if category_meta.setdefault(cat_id, sheet) != sheet:
            raise CatalogError("Category identity collision")
        es, ie = clean_params(src, canonicalize), clean_params(alt, canonicalize)
        family = family_name(cat_id, es)
        sid = "series-" + digest(cat_id, family)
        if family_keys.setdefault(sid, (cat_id, family)) != (cat_id, family):
            raise CatalogError("Series identity collision")
        s1, s2, fp = ({"library": r[path + " Path"], "ref": r[path + " Ref"]} for r, path in ((es, "Library"), (ie, "Library"), (es, "Footprint")))
        if fp != {"library": ie["Footprint Path"], "ref": ie["Footprint Ref"]}:
            raise CatalogError(f"ESKD/IEC footprint mismatch for {ident}")
        s1id, s2id, fpid = (asset_id(obj["library"], obj["ref"], kind) for obj, kind in ((s1, "symbol"), (s2, "symbol"), (fp, "footprint")))
        key = (s1id, s2id, fpid)
        cid = "card-" + digest(*key)
        if card_keys.setdefault(cid, key) != key:
            raise CatalogError("Geometry identity collision")
        ca = cards.setdefault(cid, {"id": cid, "categoryId": cat_id, "seriesId": sid, "categoryIds": [], "seriesIds": [],
                                   "footprintId": fpid, "eskdSymbolId": s1id, "iecSymbolId": s2id,
                                   "entryIds": [], "representativeId": ident})
        for item, field in ((cat_id, "categoryIds"), (sid, "seriesIds")):
            if item not in ca[field]:
                ca[field].append(item)
        ca["entryIds"].append(ident)
        group = categories.setdefault(cat_id, {"id": cat_id, "name": sheet, "iecName": iec_sheet, "count": 0, "cards": set(), "series": {}})
        group["count"] += 1
        group["cards"].add(cid)
        se = group["series"].setdefault(sid, {"id": sid, "name": family, "count": 0, "cards": set()})
        se["count"] += 1
        se["cards"].add(cid)
        symbols.update((s1id, s2id)); footprints.add(fpid)
        spiced += bool(es.get("Sim File"))
        ds = {}
        if d := es.get("Datasheet"):
            if d.startswith(("https://", "http://")):
                ds["url"] = d
                external_only += 1
            else:
                ds = {"path": d, "url": base + quote(d, safe="/")}
                datasheets.add(d)
        else:
            none += 1
        if u := es.get("ComponentLink2URL"):
            if u.startswith(("https://", "http://")):
                ds["externalUrl"] = u
        ent = {"id": ident, "categoryId": cat_id, "seriesId": sid, "cardId": cid,
               "mpn": es.get("MPN", ""), "manufacturer": es.get("Manufacturer", ""), "value": es.get("Value", ""),
               "package": es.get("Package", ""), "description": es.get("Description", ""),
               "parameters": {k: es[k] for k in SUMMARY_PARAMS if k in es},
               "source": {"eskd": s1, "iec": s2, "footprint": fp}, "datasheet": ds, "hasSpice": bool(es.get("Sim File"))}
        # IEC values are frequently language-specific (including units). Include
        # the distinct searchable labels without duplicating both full workbooks.
        ent["searchAliases"] = list(dict.fromkeys(str(ie[k]) for k in (
            "Value", "Package", "Description", "Type", "Family", "Series", "ESKD_value",
            "Color", "ChannelType", "Tolerance", "Voltage", "Power", "Configuration", "PinMapping") if k in ie and ie[k] != es.get(k)))
        # Fixed-size hash shards cap the request size for one selected component,
        # without 2,003 duplicate individual asset indexes.
        shard = digest(ident)[:2]
        ent["detailsUrl"] = f"data/details/{shard}.json"
        entries.append(ent)
        links = []
        for k, v in es.items():
            if k == "Datasheet" or k == "HelpURL" or re.fullmatch(r"ComponentLink\d+URL", k):
                url = v if v.startswith(("https://", "http://")) else base + quote(v, safe="/")
                label = es.get(k[:-3] + "Description", k) if k.endswith("URL") else k
                if not any(link["url"] == url for link in links):
                    links.append({"label": label, "url": url})
        # Overlay can reconstruct the EN/IEC workbook exactly (including
        # removed or empty fields). Every nonempty field survives this projection.
        overrides = {k: ie.get(k) for k in sorted(es.keys() | ie.keys()) if es.get(k) != ie.get(k)}
        details[shard][ident] = {"parameters": es, "iecOverrides": overrides, "links": links,
                                 "row": {"eskd": en, "iec": ien}}
    if not entries:
        raise CatalogError("Empty catalog")
    cat_list = sorted(categories.values(), key=lambda c: (c["id"] == "connectors", known_order.get(c["name"], 1000), natural(c["name"])))
    for c in cat_list:
        c["cardCount"] = len(c.pop("cards"))
        c["series"] = sorted(c["series"].values(), key=lambda s: natural(s["name"]))
        for s in c["series"]:
            s["cardCount"] = len(s.pop("cards"))
    counts = {"entries": len(entries), "cards": len(cards), "footprints": len(footprints), "symbols": len(symbols),
              "categories": len(cat_list), "series": sum(len(x["series"]) for x in cat_list), "spiceEntries": spiced,
              "localDatasheetFiles": len(datasheets), "remoteOnlyDatasheetEntries": external_only, "withoutDatasheet": none}
    return ({"schemaVersion": SCHEMA_VERSION, "build": {**build, "counts": counts}, "categories": cat_list,
             "entries": entries, "cards": list(cards.values())}, details)


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(obj, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            f.write("\n")
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    temp.chmod(0o644)
    temp.replace(path)


def build_catalog(root, out, commit=None, github_repo=None):
    root, out = root.resolve(), out.resolve()
    if out == root or any(out.is_relative_to(root / p) for p in (".git", *SOURCE_SCOPE)):
        raise CatalogError("Refusing to overwrite source files: choose a separate build output")
    meta = metadata(root, commit, github_repo)
    db, loc = read_sources(root)
    canonicalize = lru_cache(maxsize=None)(lambda v, folder: clean_local(root, v, folder))
    cat, ds = assemble(db, loc, meta, canonicalize)
    # Immutable shard URLs prevent a cached catalog from silently opening the
    # details of a different version during a Pages update. The index is the
    # final atomic write. Reuse an existing shard only on exact bytes.
    shard_urls = {}
    for shard, values in sorted(ds.items()):
        obj = {"schemaVersion": SCHEMA_VERSION, "commit": meta["commit"], "entries": values}
        payload = (json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n").encode()
        key = hashlib.sha256(payload).hexdigest()[:16]
        rel = f"data/details/{shard}-{key}.json"
        shard_urls[f"data/details/{shard}.json"] = rel
        target = out / rel
        if not target.is_file() or target.read_bytes() != payload:
            dump(target, obj)
    for entry in cat["entries"]:
        entry["detailsUrl"] = shard_urls[entry["detailsUrl"]]
    dump(out / "data" / "catalog.json", cat)
    # Clean only our own exactly named obsolete shards on a repeated build.
    # Pages publishes a coherent snapshot; production orchestration stages a
    # fresh distribution directory so previously removed entries never linger.
    current = set(shard_urls.values())
    for file in (out / "data" / "details").glob("*.json"):
        if (re.fullmatch(r"[a-f0-9]{2}(?:-[a-f0-9]{16})?\.json", file.name)
                and file.relative_to(out).as_posix() not in current):
            file.unlink()
    return cat["build"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "dist")
    parser.add_argument("--source-commit", help="optional pinned library revision (hash)")
    parser.add_argument("--github-repo", help="owner/repo; defaults to origin without credentials")
    a = parser.parse_args()
    try:
        print(json.dumps(build_catalog(a.repo, a.out, a.source_commit, a.github_repo), ensure_ascii=False))
    except (CatalogError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"build_catalog: {exc}\n")


if __name__ == "__main__":
    main()
