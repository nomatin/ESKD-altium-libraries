#!/usr/bin/env python3
"""Stage two independent artifacts: static Pages UI + unique STEP payloads.

Default: a local Pages-subpath emulation under one HTTP origin.
Optional --asset-base URL creates production-style links without uploading anything.
No GitHub API calls; no Git history changes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

HERE = Path(__file__).resolve().parents[1]
PAGES_NAME = "ESKD-altium-libraries"
ASSET_NAME = "catalog-assets"
MARKER = ".catalog-emulation.json"
ARTIFACT = {"artifactKind":"eskd-pages-emulation","schemaVersion":1}

def owned(path):
    try:return not path.is_symlink() and json.loads((path/MARKER).read_text(encoding="utf-8"))==ARTIFACT
    except (OSError,ValueError):return False


def sha_step(path: Path) -> str:
    h = hashlib.sha256()
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    with opener(path, "rb") as f:
        first = f.read(512)
        if b"ISO-10303-21" not in first:
            raise ValueError(f"{path.name}: not STEP")
        h.update(first)
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def stage(source: Path, dest: Path, asset_base: str | None, replace: bool = False) -> dict:
    if dest.exists() and (not replace or not owned(dest) or not (dest / "staging-report.json").is_file() or not (dest / PAGES_NAME / ".nojekyll").is_file() or not (dest / ASSET_NAME / ".nojekyll").is_file()):
        raise FileExistsError("Existing output is not approved generated emulation; choose a fresh directory or --replace a verified previous build.")
    if source.resolve() in dest.resolve().parents:
        raise ValueError("Emulation must not be written inside the source site.")
    source = source.resolve()
    data_path = source / "data/models.json"
    models = json.loads(data_path.read_text(encoding="utf-8"))
    if not (source / "index.html").exists():
        raise FileNotFoundError("Run full build first.")
    if asset_base:
        u = urlsplit(asset_base)
        if u.scheme != "https" or not u.netloc or u.username or u.password or u.query or u.fragment:
            raise ValueError("--asset-base must be a plain HTTPS directory URL")
        asset_base = asset_base.rstrip("/")
    tmp = Path(tempfile.mkdtemp(prefix=".pages-stage-", dir=dest.parent))
    pages, assets = tmp / PAGES_NAME, tmp / ASSET_NAME
    assets.mkdir()
    emitted: dict[str, dict] = {}
    verified = {}
    refs = direct = 0
    try:
        # Keep the application, thumbnails, vector graphics and small manifests.
        # Move the heavy model files out of the Pages artifact.
        def ignore(folder, names):
            rel = Path(folder).resolve().relative_to(source)
            return ["models"] if rel == Path("assets") and "models" in names else []
        shutil.copytree(source, pages, ignore=ignore)
        for footprint, info in models.get("footprints", {}).items():
            for model in info.get("models", []):
                rel = model.get("localUrl")
                if not rel:
                    continue
                p = PurePosixPath(rel)
                if p.parts[:2] != ("assets", "models") or p.is_absolute() or ".." in p.parts:
                    raise ValueError(f"{footprint}: unexpected model path")
                original = source.joinpath(*p.parts)
                if not original.is_file():
                    raise FileNotFoundError(f"{footprint}: missing model payload")
                digest = model.get("sha256")
                if not isinstance(digest, str) or len(digest) != 64:
                    raise ValueError(f"{footprint}: missing source STEP SHA")
                name = original.name
                if name not in verified:
                    actual = sha_step(original)
                    if actual != digest:
                        raise ValueError(f"{footprint}: model content SHA mismatch")
                    verified[name] = actual
                elif verified[name] != digest:
                    raise ValueError("Different STEP payloads share a generated filename")
                refs += 1
                raw = model.get("url")
                if asset_base and raw and model.get("source", {}).get("kind") == "repository-step":
                    # Real production can fetch the exact existing source file.
                    u = urlsplit(raw)
                    if u.scheme != "https" or u.hostname != "raw.githubusercontent.com":
                        raise ValueError("Invalid pinned repository asset URL")
                    model.pop("localUrl", None)
                    direct += 1
                else:
                    if name not in emitted:
                        shutil.copy2(original, assets / name)
                        emitted[name] = {"sha256": digest, "bytes": original.stat().st_size}
                    model["localUrl"] = (asset_base + "/" if asset_base else "../" + ASSET_NAME + "/") + quote(name)
        (pages / "data/models.json").write_text(json.dumps(models, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
        (assets / ".nojekyll").touch()
        (assets / "manifest.json").write_text(json.dumps({"schemaVersion": 1, "assets": emitted}, ensure_ascii=False, indent=2), encoding="utf-8")
        report = {"mode": "production-style" if asset_base else "local-emulation", "modelReferences": refs,
                  "uniquePayloads": len(emitted), "directRepositoryStepLinks": direct,
                  "pagesBytes": sum(p.stat().st_size for p in pages.rglob("*") if p.is_file()),
                  "modelAssetBytes": sum(p.stat().st_size for p in assets.rglob("*") if p.is_file())}
        (tmp / "staging-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (tmp / MARKER).write_text(json.dumps(ARTIFACT,sort_keys=True),encoding="utf-8")
        old = dest.with_name(dest.name + ".previous")
        if old.exists():
            raise FileExistsError("Previous staging backup exists; review it before replacing.")
        if dest.exists():dest.rename(old)
        try:tmp.rename(dest)
        except Exception:
            if old.exists() and not dest.exists():old.rename(dest)
            raise
        if old.exists():shutil.rmtree(old)
        return report
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE / "dist")
    parser.add_argument("--out", type=Path, default=HERE / "emulation")
    parser.add_argument("--asset-base", help="Actual versioned HTTPS model asset directory (future deployment only).")
    parser.add_argument("--replace", action="store_true", help="Atomically replace a previous generated emulation only.")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    print(json.dumps(stage(args.source, args.out, args.asset_base, args.replace), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
