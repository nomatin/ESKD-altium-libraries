#!/usr/bin/env python3
"""Stage pinned browser libraries locally; npm ci --ignore-scripts must run first."""
import argparse, shutil, gzip, hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
def stage(out):
    packages=HERE/'tools/viewer-deps/node_modules'; target=out/'vendor/step3d';target.mkdir(parents=True,exist_ok=True)
    for name in ('three.module.js','three.core.js'):shutil.copy2(packages/'three/build'/name,target/name)
    ctr=(packages/'three/examples/jsm/controls/OrbitControls.js').read_text()
    if "from 'three'" not in ctr:raise ValueError('OrbitControls imports changed; review vendor pin')
    (target/'OrbitControls.js').write_text(ctr.replace("from 'three'","from './three.module.js'"))
    shutil.copy2(packages/'three/LICENSE',target/'LICENSE-three.txt')
    for name in ('occt-import-js.js','license.occt-import-js.txt','license.occt.txt'):
        shutil.copy2(packages/'occt-import-js/dist'/name,target/name)
    wasm=(packages/'occt-import-js/dist/occt-import-js.wasm').read_bytes()
    if hashlib.sha256(wasm).hexdigest()!='33391fc9d94ea5c869a6718488bf0a9a464222bac9bdc764dfe1690cef281952':
        raise ValueError('Unexpected OCCT wasm binary; update pinned source, lockfile, integrity and worker together')
    (target/'occt-import-js.wasm.gz').write_bytes(gzip.compress(wasm,compresslevel=9,mtime=0))
    (target/'SOURCES.txt').write_text('''Three.js r188 (MIT), https://github.com/mrdoob/three.js/tree/r188
OrbitControls modified only to resolve its three import from the same directory.
occt-import-js 0.0.23 (LGPL-2.1), exact sources and build scripts:
https://github.com/kovacsv/occt-import-js/tree/c2148e54b456b571238d35cac037d304053d64b2
OCCT submodule from that commit: d2abb6d844231cb8f29be6894440874a4700e4a5
https://github.com/Open-Cascade-SAS/OCCT/tree/d2abb6d844231cb8f29be6894440874a4700e4a5
Emscripten version pinned by upstream tools/setup_emscripten_win.bat: 3.1.69.
Use the upstream CMakeLists.txt, tools/build_wasm* scripts and recursive submodules:
npm distribution: https://registry.npmjs.org/occt-import-js/-/occt-import-js-0.0.23.tgz
The loader is unmodified. The replaceable wasm binary is carried as lossless gzip
(identical to the npm wasm bytes after decompression). Open CASCADE Technology
is used via the shipped wasm module; see both included licenses.
These notices apply to software only, not to any catalog CAD assets.
''')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=HERE/'dist');stage(a.parse_args().out)
