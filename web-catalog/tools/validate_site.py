#!/usr/bin/env python3
"""Independent static-output integrity gate. No writes except optional report.

Check source identity/parity, generated manifests and asset safety; actual browser
interaction is separately tested by Playwright and human screenshot review.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import io
import gzip
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

import openpyxl
from PIL import Image
from schema import asset_id, canonical_library

PRIVATE = re.compile(r"(?:[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/]|/workspace/scratch/|/home/[^/]+/\.codex/|github_pat_[A-Za-z0-9_]{20,}|ghp_[A-Za-z0-9]{20,})", re.I)


def source_rows(path: Path) -> dict[str, dict]:
    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    found = {}
    for sheet in book.worksheets:
        rows = sheet.values
        headers = [str(x).strip() if x is not None else "" for x in next(rows)]
        for row in rows:
            record = dict(zip(headers, row))
            cid = record.get("ID")
            if cid is None or not str(cid).strip():
                continue
            cid = str(cid).strip()
            if cid in found:
                raise ValueError(f"{path.name}: duplicate ID {cid}")
            found[cid] = record
    book.close()
    return found


def block(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def audit(repo: Path, out: Path) -> dict:
    errors, warnings = [], []
    counts = collections.Counter()
    asset_cache = {}
    def error(msg):
        errors.append(str(msg))
    def warn(msg):
        warnings.append(str(msg))
    def read_json(rel):
        p = out / rel
        text = p.read_text(encoding="utf-8")
        if PRIVATE.search(text):
            error(f"Private local path or secret-like text: {rel}")
        return json.loads(text)
    def local_asset(rel, context, expected=None):
        if not isinstance(rel, str) or not rel:
            error(f"{context}: absent asset path")
            return None
        parsed = urlsplit(rel)
        if parsed.scheme or parsed.netloc:
            error(f"{context}: expected local static asset, got external URL")
            return None
        pure = PurePosixPath(unquote(parsed.path))
        if pure.is_absolute() or ".." in pure.parts:
            error(f"{context}: unsafe path {rel}")
            return None
        p = (out / pure).resolve()
        if out.resolve() not in p.parents or not p.is_file():
            error(f"{context}: missing file {rel}")
            return None
        if expected and p.suffix.lower() not in expected:
            error(f"{context}: unexpected extension {p.suffix}")
        asset_cache[str(p)] = p.stat().st_size
        return p
    def safe_svg(p, context):
        if p is None:
            return set()
        try:
            root = ET.parse(p).getroot()
        except (ET.ParseError, OSError) as exc:
            error(f"{context}: invalid SVG {exc}")
            return set()
        if block(root.tag) != "svg" or not root.get("viewBox"):
            error(f"{context}: SVG root/viewBox missing")
        layers = set()
        for elem in root.iter():
            if block(elem.tag) in {"script", "foreignobject"}:
                error(f"{context}: unsafe SVG element {block(elem.tag)}")
            if elem.get("data-layer") is not None:
                layers.add(elem.get("data-layer"))
            for k, v in elem.attrib.items():
                if block(k).startswith("on") or re.match(r"\s*javascript:", v, re.I):
                    error(f"{context}: executable SVG attribute")
        return layers

    a, b = source_rows(repo / "MY_LIB.xlsx"), source_rows(repo / "MY_LIB_IEC.xlsx")
    if set(a) != set(b):
        error("Source ESKD/IEC IDs differ")
    cat = read_json("data/catalog.json")
    gfx = read_json("data/graphics.json")
    models = read_json("data/models.json")
    commit=cat.get("build",{}).get("commit")
    if not commit or gfx.get("sourceCommit")!=commit or models.get("build",{}).get("commit")!=commit:
        error("Catalog, graphics and 3D source revisions do not match")
    for p in (out/"data").rglob("*.json"):
        if PRIVATE.search(p.read_text(encoding="utf-8")):error(f"Private local path or secret-like text: {p.relative_to(out)}")
    for x, name in [(cat, "catalog"), (gfx, "graphics"), (models, "models")]:
        if x.get("schemaVersion") != 1:
            error(f"{name}: unsupported schema")
    for manifest, folders in ((gfx, ("footprints", "symbols")), (models, ("boards", "previews"))):
        actual = hashlib.sha256()
        for folder in folders:
            for path in sorted((out/"assets"/folder).rglob("*")):
                if path.is_file():
                    label = path.relative_to(out).as_posix().encode()
                    actual.update(len(label).to_bytes(4, "big") + label + hashlib.sha256(path.read_bytes()).digest())
        if manifest.get("assetVersion") != actual.hexdigest():
            error(f"{folders}: media asset version does not match actual output")
    entries = cat.get("entries", [])
    cards = cat.get("cards", [])
    eb = {e["id"]: e for e in entries}
    cb = {c["id"]: c for c in cards}
    if len(eb) != len(entries) or set(eb) != set(a):
        error("Catalog IDs missing, duplicated or not source-derived")
    if len(cb) != len(cards):
        error("Duplicate card IDs")
    expected_groups = collections.defaultdict(set)
    sfps, ssyms = set(), set()
    for cid in set(a) & set(b) & set(eb):
        e, va, vb = eb[cid], a[cid], b[cid]
        try:
            sa = asset_id(va["Library Path"], va["Library Ref"], "symbol")
            sb = asset_id(vb["Library Path"], vb["Library Ref"], "symbol")
            fp = asset_id(va["Footprint Path"], va["Footprint Ref"], "footprint")
            fp2 = asset_id(vb["Footprint Path"], vb["Footprint Ref"], "footprint")
            if fp != fp2:
                error(f"{cid}: unequal source footprint references")
            card = cb[e["cardId"]]
            expected_groups[(sa, sb, fp)].add(cid)
            ssyms.update([sa, sb]); sfps.add(fp)
            if (card["eskdSymbolId"], card["iecSymbolId"], card["footprintId"]) != (sa, sb, fp):
                error(f"{cid}: card does not map to paired source")
            if cid not in card["entryIds"]:
                error(f"{cid}: missing in referenced card")
            if e.get("detailsUrl"):
                local_asset(e["detailsUrl"], f"{cid} details", {".json"})
        except (KeyError, ValueError, TypeError) as exc:
            error(f"{cid}: {exc}")
    if len(expected_groups) != len(cards):
        error("Card count not equal source unique tuple count")
    for card in cards:
        key = (card["eskdSymbolId"], card["iecSymbolId"], card["footprintId"])
        if set(card["entryIds"]) != expected_groups.get(key, set()):
            error(f"{card['id']}: incorrect group membership")
        if len(set(card["entryIds"])) != len(card["entryIds"]):
            error(f"{card['id']}: duplicate member")
        if card.get("representativeId") not in card["entryIds"]:
            error(f"{card['id']}: invalid representative")
    counts.update(entries=len(entries), cards=len(cards), source_symbols=len(ssyms), source_footprints=len(sfps))
    symbols, footprints = gfx.get("symbols", {}), gfx.get("footprints", {})
    if not ssyms <= set(symbols):
        error(f"Missing symbol manifest keys: {len(ssyms-set(symbols))}")
    if not sfps <= set(footprints):
        error(f"Missing footprint manifest keys: {len(sfps-set(footprints))}")
    for sid in ssyms & set(symbols):
        item = symbols[sid]
        if not item.get("views"):
            if not item.get("reason"):
                error(f"{sid}: no views and no explicit reason")
            counts["symbols_without_views"] += 1
            continue
        counts["symbols_with_views"] += 1
        if item.get("preview"):local_asset(item["preview"],f"{sid} symbol preview",{".svg",".webp",".png"})
        for view in item["views"]:
            p = local_asset(view.get("svg"), f"{sid} view", {".svg"})
            safe_svg(p, sid); counts["symbol_views"] += p is not None
    for fid in sfps & set(footprints):
        item = footprints[fid]
        if not item.get("svg"):
            if not item.get("reason"):
                error(f"{fid}: no SVG and no explicit reason")
            counts["footprints_without_svg"] += 1
            continue
        if item.get("preview"):local_asset(item["preview"],f"{fid} footprint preview",{".svg",".webp",".png"})
        p = local_asset(item["svg"], f"{fid} footprint", {".svg"})
        layers = safe_svg(p, fid)
        listed = {layer["id"] for layer in item.get("layers", [])}
        if listed and not listed <= layers:
            error(f"{fid}: advertised layer ids absent from SVG")
        if not listed:
            warn(f"{fid}: no advertised layers")
        counts["footprints_with_svg"] += p is not None
        counts["footprint_layer_groups"] += len(layers)
    fmodels = models.get("footprints", {})
    if not sfps <= set(fmodels):
        error(f"Missing model manifest keys: {len(sfps-set(fmodels))}")
    diag_summary = models.get("build", {}).get("brepQuality", {}).get("sourceDiagnostics")
    unique_diagnostics = {}
    if not isinstance(diag_summary, dict):
        error("Missing native STEP source/transfer diagnostic summary")
    for fid in sfps & set(fmodels):
        item = fmodels[fid]
        status = item.get("status", "unspecified")
        counts[f"model_{status}"] += 1
        if item.get("preview"):
            p = local_asset(item["preview"], f"{fid} 3D preview", {".webp"})
            if p is not None:
                counts["model_previews"] += 1
                try:
                    raw = p.read_bytes(); meta = item["previewMeta"]
                    if (item.get("previewStatus") != "ready" or len(raw) != meta["bytes"] or
                        hashlib.sha256(raw).hexdigest() != meta["sha256"]):
                        error(f"{fid}: preview integrity receipt does not match")
                    with Image.open(io.BytesIO(raw)) as im:
                        im.load()
                        if im.format != "WEBP" or list(im.size) != meta["dimensions"] or not im.convert("RGBA").getchannel("A").getbbox():
                            error(f"{fid}: invalid/blank preview raster")
                except (OSError, KeyError, ValueError, TypeError) as exc:
                    error(f"{fid}: preview cannot be verified: {exc}")
        elif item.get("previewStatus") != "unsupported" or not item.get("previewError"):
            error(f"{fid}: missing generated preview without explicit failure")
        else:
            warn(f"{fid}: explicitly unsupported preview: {item['previewError']}")
        board = item.get("board", {})
        p = local_asset(board.get("url"), f"{fid} board geometry", {".json", ".gz"})
        if p is not None:
            try:
                raw = gzip.decompress(p.read_bytes()) if p.suffix.lower() == ".gz" else p.read_bytes()
                if len(raw) != board["byteLength"] or hashlib.sha256(raw).hexdigest() != board["sha256"]:
                    error(f"{fid}: board geometry receipt does not match")
                json.loads(raw)
            except (OSError, EOFError, KeyError, ValueError, TypeError) as exc:
                error(f"{fid}: board geometry cannot be verified: {exc}")
        if status != "ready" and not item.get("reason"):
            warn(f"{fid}: {status} without a reason")
        if status == "ready" and not item.get("models"):
            error(f"{fid}: ready without models")
        for model in item.get("models", []):
            diag = model.get("brep", {}).get("diagnostics")
            if (not isinstance(diag, dict) or diag.get("status") not in ("clear", "reported", "unavailable") or
                not all(isinstance(diag.get(key), dict) for key in ("reader", "syntax", "transfer"))):
                error(f"{fid}: STEP diagnostic status unavailable or incomplete in manifest")
            else:
                digest = model.get("sha256")
                if unique_diagnostics.setdefault(digest, diag) != diag:
                    error(f"{fid}: equal STEP content has different diagnostic receipts")
            path = model.get("localUrl") or model.get("localPath")
            if not path:
                url = model.get("url") or ""
                if url and not urlsplit(url).scheme:
                    path = url
            if path:
                p = local_asset(path, f"{fid} model", {".step", ".stp", ".glb", ".gltf", ".gz"})
                if p and p.suffix.lower() in {".step", ".stp"} and b"ISO-10303-21" not in p.open("rb").read(512):
                    error(f"{fid}: local asset is not a STEP file")
                if p and p.suffix.lower() == ".gz":
                    try:
                        with gzip.open(p,"rb") as f:
                            if b"ISO-10303-21" not in f.read(512):error(f"{fid}: compressed asset is not STEP")
                    except OSError as exc:error(f"{fid}: corrupt gzip asset {exc}")
                if p and p.suffix.lower() == ".glb" and p.open("rb").read(4) != b"glTF":
                    error(f"{fid}: local asset is not GLB")
            elif not model.get("url"):
                error(f"{fid}: ready model has no resolvable URL")
    counts["unique_step_diagnostic_receipts"] = len(unique_diagnostics)
    if isinstance(diag_summary, dict):
        def reported(check): return bool(check.get("failures") or check.get("warnings") or check.get("nativeMessages"))
        for key, actual in {
            "filesWithReaderMessages":sum(bool(d["reader"].get("nativeMessages")) for d in unique_diagnostics.values()),
            "filesWithUnresolvedReference":sum(bool(d["reader"].get("unresolvedReferenceMessages")) for d in unique_diagnostics.values()),
            "filesWithSyntaxDiagnostics":sum(reported(d["syntax"]) for d in unique_diagnostics.values()),
            "filesWithTransferDiagnostics":sum(reported(d["transfer"]) for d in unique_diagnostics.values()),
            "unavailable":sum(d["status"]=="unavailable" for d in unique_diagnostics.values()),
        }.items():
            if diag_summary.get(key) != actual: error(f"STEP diagnostic aggregate mismatch: {key}")
    counts["checked_distinct_asset_paths"] = len(asset_cache)
    counts["checked_asset_bytes"] = sum(asset_cache.values())
    return {"ok": not errors, "counts": dict(counts), "errors": errors, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "dist")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = audit(args.repo.resolve(), args.out.resolve())
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**result, "errors": result["errors"][:20], "warnings": result["warnings"][:20]}, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
