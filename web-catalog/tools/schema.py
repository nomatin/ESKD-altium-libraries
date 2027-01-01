"""Stable source identity contract shared by web catalog generators."""
from __future__ import annotations
import hashlib
from pathlib import PurePosixPath

def canonical_library(path: str, kind: str) -> str:
    if kind not in {"symbol", "footprint"}:
        raise ValueError(f"Unknown kind: {kind}")
    prefix = "Symbols" if kind == "symbol" else "Footprints"
    s = str(path).strip().replace("\\", "/")
    chunks = [p for p in s.split("/") if p and p != "."]
    # Catalog paths are either repo-relative or absolute paths ending in the repository's subdirectory.
    for i, part in enumerate(chunks):
        if part.casefold() == prefix.casefold():
            chunks = [prefix, *chunks[i+1:]]
            break
    else:
        if len(chunks) != 1:
            raise ValueError(f"Invalid source library path for {kind}")
        chunks = [prefix, *chunks]
    if len(chunks) < 2 or any(x == ".." for x in chunks):
        raise ValueError(f"Unsafe library path for {kind}")
    suffix = ".schlib" if kind=="symbol" else ".pcblib"
    if not chunks[-1].casefold().endswith(suffix):
        raise ValueError(f"Unexpected extension for {kind}")
    return str(PurePosixPath(*chunks))

def asset_id(path: str, ref: str, kind: str) -> str:
    source=canonical_library(path,kind)
    if not str(ref).strip(): raise ValueError("Empty ref")
    return ("s-" if kind=="symbol" else "f-")+hashlib.sha256((source+"\n"+str(ref).strip()).encode("utf-8")).hexdigest()[:16]
