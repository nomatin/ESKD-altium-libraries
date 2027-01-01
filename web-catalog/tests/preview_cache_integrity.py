#!/usr/bin/env python3
"""Verify incomplete/interrupted WebP cache entries are never served as hits."""
import hashlib,io,json,sys,tempfile
from pathlib import Path
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from model_previews import valid_cache,atomic_bytes
def check():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'sample.webp';tmp=io.BytesIO();im=Image.new('RGBA',(72,32));ImageDraw.Draw(im).rectangle([5,4,43,21],fill=(32,70,80,255));im.save(tmp,'WEBP');raw=tmp.getvalue()
        assert not valid_cache(path,72,32)
        atomic_bytes(path,raw);assert not valid_cache(path,72,32)
        meta={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'dimensions':[72,32]}
        atomic_bytes(path.with_suffix('.json'),json.dumps(meta).encode());assert valid_cache(path,72,32);assert not valid_cache(path,32,72)
        atomic_bytes(path,raw[:24]);assert not valid_cache(path,72,32)
        atomic_bytes(path,raw[:-1]+bytes([raw[-1]^16]));assert not valid_cache(path,72,32)
        atomic_bytes(path,raw);atomic_bytes(path.with_suffix('.json'),b'{');assert not valid_cache(path,72,32)
        atomic_bytes(path.with_suffix('.json'),json.dumps({'status':'unsupported'}).encode());assert not valid_cache(path,72,32)
    print('8 preview-cache cases passed (missing, interrupted write, valid, wrong size, truncated, wrong hash, malformed receipt, unsupported)')
if __name__=='__main__':check()
