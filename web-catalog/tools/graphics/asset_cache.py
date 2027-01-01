"""Private, optional local cache. Never trust a blob without checking its SHA-256.
Per-library granularity: edits to one source invalidate all selections in that
library, not the artwork of unrelated libraries. Cache never goes in the site.
"""
from __future__ import annotations
import hashlib, json, platform, shutil, tempfile
from pathlib import Path
from importlib.metadata import version
import sys

def digest(blob):return hashlib.sha256(blob).hexdigest()
def json_bytes(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def file_digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def runtime_signature():
    from altium_monkey.altium_font_resolver import build_default_font_resolver_config
    from PIL import features
    import cairocffi,fitz
    here=Path(__file__).resolve().parent
    gen=[here.parent/'build_graphics.py',here.parent/'schema.py',here/'symbols.py',here/'fields.py',here/'footprints.py',here/'thumbnails.py',Path(__file__)]
    scripts={p.name:file_digest(p) for p in gen}
    dists=('altium-monkey','PyMuPDF','Pillow','CairoSVG','numpy','freetype-py','fonttools','uharfbuzz','wn-geometer','shapely','skia-python',
           'cairocffi','cffi','tinycss2','cssselect2','lxml','lz4','msgspec','jsonschema-rs','pybind11','webencodings')
    versions={d:version(d) for d in dists}
    config=build_default_font_resolver_config()
    # Use the actual font search directories (system/configured/bundled).
    # Duplicates/relocations of equivalent builds do not depend on host paths.
    # Include the bytes of every font candidate, not merely "osifont" or mtime:
    # newly added source fonts and even same-size same-mtime replacement matter.
    fonts=[];seen={}
    for i,base in enumerate(config.search_dirs):
        if not base.is_dir():continue
        for font in sorted(base.rglob('*')):
            if font.suffix.lower() not in {'.ttf','.ttc','.otf','.otc','.woff','.woff2'} or not font.is_file():continue
            key=font.resolve()
            if key not in seen:seen[key]=file_digest(font)
            fonts.append([i,font.relative_to(base).as_posix(),seen[key]])
    aliases={k:(file_digest(Path(p)) if Path(p).is_file() else None) for k,p in config.alias_to_path.items()}
    platform_info=[platform.system(),platform.machine(),platform.libc_ver(),sys.implementation.name,sys.version.split()[0],
                   cairocffi.cairo_version_string(),features.version('webp'),features.version('freetype2'),fitz.VersionBind]
    return digest(json_bytes({'version':2,'scripts':scripts,'versions':versions,'machine':platform_info,'fontFiles':fonts,
                 'fontMode':str(config.mode),'aliases':aliases,'subs':config.substitutions,
                 'generic':[config.generic_sans_fallbacks,config.generic_serif_fallbacks,config.generic_mono_fallbacks]}))

def cache_key(signature,kind,lib,source_sha,units):
    return digest(json_bytes([signature,kind,lib,source_sha,sorted([r,id] for r,id in units)]))

def file_set(records,kind):
    expected=set();prefix=f'assets/{kind}s/'
    for aid,rec in records.items():
        if rec.get('status')!='ready':raise ValueError('Ref was not completely rendered')
        urls=[rec['preview']]
        if kind=='symbol':urls.extend(v['svg'] for v in rec['views'])
        else:urls.append(rec['svg'])
        for url in urls:
            if not isinstance(url,str) or not url.startswith(prefix):raise ValueError('Invalid cache asset prefix')
            name=url[len(prefix):]
            if not name or Path(name).name!=name or not name.startswith(aid) or not name.endswith(('.svg','.webp')):
                raise ValueError('Invalid generated asset name')
            expected.add(name)
    return expected

def read(entry,key,kind,lib,names,dest):
    """Cold fallback if stale/incomplete. No half-trusted files are copied."""
    path=entry/'receipt.json'
    if not path.is_file() or entry.is_symlink() or path.is_symlink():return None
    try:
        log=json.loads(path.read_text(encoding='utf-8'));rows=log['records']
        if log['key']!=key or {(v['ref'],aid) for aid,v in rows.items()}!=set(names):return None
        if any(v['library']!=lib for v in rows.values()):return None
        files=file_set(rows,kind)
        if files!=set(log['sha256']):return None
        for name in files:
            p=entry/name
            if p.is_symlink() or not p.is_file() or file_digest(p)!=log['sha256'][name]: return None
        dest.mkdir(parents=True,exist_ok=True)
        for name in files:shutil.copyfile(entry/name,dest/name)
        return rows
    except (OSError,ValueError,TypeError,KeyError):return None

def write(entry,key,kind,records,art):
    """Publish only a complete disposable local cache unit, race safe for parallel builders."""
    if entry.exists():
        # A concurrent valid producer wins. A corrupted pre-existing unit is
        # bypassed without destructive replacement; the build still succeeds.
        return
    entry.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.incoming-',dir=entry.parent))
    try:
        files=file_set(records,kind); hashes={}
        for name in sorted(files):
            shutil.copyfile(art/name,stage/name); hashes[name]=file_digest(stage/name)
        (stage/'receipt.json').write_bytes(json_bytes({'key':key,'records':records,'sha256':hashes}))
        try:stage.rename(entry)
        except OSError:
            if not entry.is_dir():raise
    finally:
        if stage.exists():shutil.rmtree(stage)
