# Browser STEP pipeline

A user opening the catalogue does not download the STEP files, wasm or Three.js.
A component card shows a pre-rendered transparent WebP. **Open 3D** alone loads
the local renderer, a small footprint-specific board geometry and the referenced
STEP. The Web Worker verifies the *decompressed* length and SHA-256, imports in
OpenCascade, tessellates in millimetres and batches triangles by CAD colour.
The main thread renders and orbits in Three.js. No cloud CAD API, tracking or GPU
server is involved. Once a model has been opened it may stay in a per-tab,
bounded 36 MiB decoded-mesh cache; closing or changing the card releases its
worker, controls, GPU scene, buffers and WebGL context.

## Where the truth lives

- Source identity: input commit from the generated catalogue; every STEP body
  is resolved via the Altium **GUID**, not its approximate filename. Native
  model fields, embedded library/index and source footprint are recorded.
- Source URL: a stand-alone file in the same git tree is offered **only on
  exact SHA-256 equality** with the PcbLib payload. Otherwise its source is the
  embedded PcbLib model. Identical payloads share one `<sha256>.step.gz`.
  Source download and interactive-render source are separate: the local mode
  works without GitHub access. A release must have a real immutable endpoint
  for extracted embedded payloads before enabling a public remote mode.
- The KiCad Altium importer's per-body transform (including compound rotation
  and translation) determines placement. In the Three.js coordinate convention
  vertices map as `T(offset_mm) Rz(−rz) Ry(−ry) Rx(−rx) S(scale)`; angles here
  refer to the **stored KiCad** clockwise values. The exported JSON contains
  their already-negated CCW angles; do not negate them again. Reference:
  [KiCad 10.0.8, render_3d_opengl.cpp](https://github.com/KiCad/kicad-source-mirror/blob/10.0.8/3d-viewer/3d_rendering/opengl/render_3d_opengl.cpp).
- Top pad locations, pad copper exposed at mask openings, drill/slot cutouts
  and front/back silkscreen **graphics** come from the imported footprint.
  Board substrate, colour, pad finish, layers' visual Z separation, margin and
  1.6 mm thickness are illustrative. No claim about a real board, plating,
  edge fit, dynamic reference text, production tolerances or fabrication is
  implied. Rule-dependent mask expansions use the importer default in this
  isolated coupon. Z=0 is the PCB top.
- Native Altium extruded bodies are shown *only if present*, not inferred by
  package. They are labelled separately from STEP. A bare pad/net tie shows
  only the coupon, and an intentionally masked net tie may look empty in 3D.
  Nominal proxies are identified explicitly. BRep validity is an independent
  check of the transferred OCCT shape, not proof of vendor accuracy, absence
  of all import diagnostics, pin mapping, fit or electrical validity.
- Native OCCT read and transfer diagnostics are recorded per unique STEP
  SHA-256, independently of transferred BRep validity. The manifest contains
  `model.brep.diagnostics.reader` (including native C++ stdout/stderr),
  `syntax` (public `ModelCheckList(False)`), and `transfer` (native transfer
  output and `TransferReader().LastCheckList()`). The exact messages are
  grouped by severity and occurrence count where OCCT supplies severity;
  native console lines retain their own wording. `clear` means that these
  channels did not report a diagnostic; `reported` means they did;
  `unavailable` means a check could not be completed. Neither `clear` nor a
  valid BRep establishes complete STEP schema/semantic validation. An
  unresolved-reference diagnostic does not establish that visible geometry
  is missing. Transfer warnings may refer to a repair already applied by
  OCCT. A valid transferred shape and diagnostic source file can coexist.
  The card's note exposes the corresponding warning, and
  `build.brepQuality.sourceDiagnostics` aggregates the distinct-file totals.
  Diagnostic-only changes invalidate the native QC receipt, not the WebP
  renderer's geometry-specific cache.

## Reproduce

Requirements: Python 3.12; altium-monkey 2026.12.25; Pillow compatible with that
version; cadquery-ocp 7.8.1.1.post1; Playwright with a working Chromium/WebGL2
(`CHROMIUM_BIN` override); KiCad 10.x with a matching `pcbnew` Python that
`KICAD_PYTHON` can select (default /usr/bin/python3); Node/npm only for
installing pinned, unmodified vendor distributions. No Altium/MixedSim use.
From the checkout:

```sh
npm ci --ignore-scripts --prefix web-catalog/tools/viewer-deps
python web-catalog/tools/build_catalog.py --repo . --out web-catalog/dist
python web-catalog/tools/build_models.py --repo . --out web-catalog/dist
python web-catalog/tests/check_3d_placement.py --dist web-catalog/dist
```

The normal full site orchestrator invokes the same generators. Models are
hashed and compressed, underlying source fingerprints and software versions
control local caches, and the same browser code produces EVERY 3D WebP from
the local model and footprint. Raster checks reject missing/very small
silhouettes; preview geometry and source-identity assertions are separate.
No production service is used. A corrupt file/required dependency/browser
is a build failure, not a valid preview. A model-specific unsupported STEP
remains explicitly labelled; its native source isn't replaced.

Use `--skip-brep --skip-previews` only for local development; do not release an
unchecked build. Optional test evidence: `reviews/STEP-placement.json`
contains the real native 3D board assembly comparisons.
