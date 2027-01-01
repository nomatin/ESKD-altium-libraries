"""Verify final deploy tree, including exact embedded-model URLs and payloads."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from prepare_pages import sha_step

def verify(root, base_url):
    data = json.loads((root / "data/models.json").read_text())
    prefix = base_url.rstrip("/") + "/catalog-assets/"
    seen = set()
    direct = 0
    for fp in data["footprints"].values():
        for m in fp.get("models", []):
            if m.get("source", {}).get("kind") == "repository-step" and m.get("url") and not m.get("localUrl"):
                u = urlsplit(m["url"])
                assert u.scheme == "https" and u.hostname == "raw.githubusercontent.com"
                direct += 1
                continue
            if not m.get("localUrl"):
                continue
            name = m["sha256"] + ".step.gz"
            assert m["localUrl"] == prefix + name, m["localUrl"]
            if name not in seen:
                assert sha_step(root / "catalog-assets" / name) == m["sha256"]
                seen.add(name)
    assert seen == {p.name for p in (root / "catalog-assets").glob("*.step.gz")}
    assert not (root / "assets/models").exists()
    assert (root / "index.html").is_file() and (root / ".nojekyll").is_file()
    assert not any(p.is_symlink() for p in root.rglob("*"))
    size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    assert size < 1_000_000_000, size
    print(json.dumps({"directRepositoryStepLinks":direct,"uniqueEmbeddedPayloads":len(seen),"bytes":size}))

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--base-url",required=True)
    a=p.parse_args()
    verify(a.root, a.base_url)
