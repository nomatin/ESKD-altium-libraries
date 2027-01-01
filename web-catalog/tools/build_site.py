#!/usr/bin/env python3
"""Build a static, local GitHub Pages catalog from the actual Altium checkout.

No network publication or repository writes (apart from the chosen output).
The build is staged and only replaces its own validated output on success.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parent
GENERATORS = ("build_catalog.py", "build_graphics.py", "build_models.py")
MANIFESTS = ("catalog.json", "graphics.json", "models.json")
MARKER = ".catalog-artifact.json"
ARTIFACT = {"artifactKind": "eskd-web-catalog", "schemaVersion": 1}

def owned(path: Path) -> bool:
    try:
        return not path.is_symlink() and json.loads((path / MARKER).read_text(encoding="utf-8")) == ARTIFACT
    except (OSError, ValueError):
        return False


def run_builder(script: str, repo: Path, out: Path) -> None:
    command = [sys.executable, str(HERE / "tools" / script), "--repo", str(repo), "--out", str(out)]
    print(f"==> {script}", flush=True)
    subprocess.run(command, cwd=HERE, check=True)


def media_digest(out: Path, sections: tuple[str, ...]) -> str:
    """Version media by actual file paths and bytes, even if source SHA is unchanged."""
    h = hashlib.sha256()
    count = 0
    for section in sorted(sections):
        folder = out / "assets" / section
        if not folder.is_dir():
            raise ValueError(f"Missing media section {section}")
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                if p.is_symlink():
                    raise ValueError("Generated media must not be a symlink")
                name = p.relative_to(out).as_posix().encode()
                with p.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").digest()
                h.update(len(name).to_bytes(4, "big")); h.update(name); h.update(digest)
                count += 1
    if count == 0:
        raise ValueError("Generated media directory is empty")
    return h.hexdigest()


def stamp_asset_versions(out: Path) -> None:
    for name, sections in (("graphics.json", ("symbols", "footprints")),
                           ("models.json", ("boards", "previews"))):
        path = out / "data" / name
        data = json.loads(path.read_text(encoding="utf-8"))
        data["assetVersion"] = media_digest(out, sections)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def validate_base(out: Path) -> None:
    manifests = {}
    for name in MANIFESTS:
        path = out / "data" / name
        if not path.is_file():
            raise ValueError(f"Missing generated manifest {name}")
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
        if data.get("schemaVersion") != 1:
            raise ValueError(f"Unexpected schema version in {name}")
        manifests[name] = data
    commit = manifests["catalog.json"].get("build", {}).get("commit")
    if not commit or manifests["graphics.json"].get("sourceCommit") != commit or manifests["models.json"].get("build", {}).get("commit") != commit:
        raise ValueError("Mixed source revisions in generated artifacts")
    if not (out / "index.html").is_file():
        raise ValueError("Missing index.html")


def copy_frontend(out: Path) -> None:
    source = HERE / "frontend"
    if not (source / "index.html").is_file():
        raise ValueError("Missing frontend/index.html")
    for item in source.iterdir():
        if item.name.startswith(".") or item.name in {"node_modules", "__pycache__", "package-lock.json", "package.json"}:
            continue
        target = out / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
        elif item.is_file():
            shutil.copy2(item, target)
    (out / ".nojekyll").touch()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--out", type=Path, default=HERE / "dist")
    parser.add_argument("--reuse-assets", action="store_true", help="For local UI iterations only: reuse the existing generated data/assets, copy frontend and revalidate.")
    args = parser.parse_args()
    repo = args.repo.resolve()
    out = args.out.resolve()
    if not (repo / "MY_LIB.xlsx").is_file() or not (repo / "MY_LIB_IEC.xlsx").is_file():
        parser.error("Expected Altium repository with both workbooks")
    if out == repo or repo not in out.parents or HERE.resolve() not in out.parents:
        parser.error("Choose an output directory inside the catalog project, never the source library directory.")
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.reuse_assets:
        if not owned(out):
            parser.error("--reuse-assets requires a verified generated catalog, not an arbitrary directory.")
        validate_base(out)
        copy_frontend(out)
        validate_base(out)
        print("Updated frontend against existing generated assets")
        return
    if out.exists() and any(out.iterdir()) and not owned(out):
        parser.error("Choose a fresh output directory instead of replacing unmarked files.")
    staging = Path(tempfile.mkdtemp(prefix=".catalog-stage-", dir=out.parent))
    old = out.with_name(out.name + ".previous")
    try:
        for builder in GENERATORS:
            run_builder(builder, repo, staging)
        copy_frontend(staging)
        stamp_asset_versions(staging)
        validate_base(staging)
        (staging / MARKER).write_text(json.dumps(ARTIFACT, sort_keys=True), encoding="utf-8")
        if old.exists():
            # Only a previous generated output created by this command.
            if not owned(old):
                raise RuntimeError(f"Refusing to remove unrelated directory: {old.name}")
            shutil.rmtree(old)
        if out.exists():
            if any(out.iterdir()) and not owned(out):
                raise RuntimeError("Existing output isn't marked as a generated site; move it before building.")
            out.rename(old)
        staging.rename(out)
        if old.exists():
            shutil.rmtree(old)
    except Exception:
        if not out.exists() and old.exists():
            old.rename(out)
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(f"Built {out.name} from source successfully")


if __name__ == "__main__":
    main()
