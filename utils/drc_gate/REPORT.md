# Cycle 2: independent reproducible DRC gate

Scope: read-only actual KiCad 10.0.8 import, exact eb559d5 archive and separately frozen final Cycle 2 sources. JLC FR4 1oz green 2L/4L, profile.json verified on official capability page. No Altium simulation.

| Scope | eb559d5 refs/pads | eb559d5 v2 raw | Cycle2 refs/pads | Cycle2 raw |
|---|---:|---:|---:|---:|
| active 2L |444/9174|7468|444/9174|7468|
| active 4L |444/9174|7466|444/9174|7466|
| reserved 2L |344/2639|1038|346/2679|1070|
| reserved 4L |344/2639|1008|346/2679|1008|

790/790 current refs imported on both layer configurations; 93+93+24+24=234 uncapped fixture shards, zero import/coverage errors and zero cross-footprint conflicts. All 27 source file hashes match latest main checkout after test. Current GCT sha prefix 2b177944, LED ffce83b2, ESKD workbook 55904192, IEC e7559d1f; full source list in cycle2_source.json.

### Active results
7402 padstack raw markers in each layer configuration: 7386 deliberate PTH empty paste, 8 repeated NPTH markers, 4 covered NetTie mask/paste, 3 Testpoint paste and 1 CP2102 EP paste. Other raw are 34/32 GCT annular, 8 GCT near-NPTH clearance, 24 CP2102 exact source mask gaps. 16,668 active silk primitives screened, 0 thin positive strokes/near-mask or text-to-legend violations; zero general/SMD/inner pad copper gap, mask-to-foreign pad screen and inner-hole screen. CP EP 3 pad objects have verified separate stencil artwork; 5 no actual paste intentional (NetTie2/TP3), known NPTH slots8/PTH slot ratio10, mask opening gaps28 (24 perimeter different-net CP, 4 same-net).

No newly identified active geometric defect. Known process exceptions remain, do not claim clean DRC or actual PCB qualification.

### Reserved findings
Historical single-board raw report 265/263 active and 708/674 reserved is not directly comparable because KiCad capped each marker category at 199. Uncapped reserved mask bridge 537 per layer, old cap hid338 markers. Supplemental 798 mask-opening pairs: 118 diff-net pad, 210 same-net, 470 involve actual mask artwork (some intentional union, not 798 physical defects); 135 silk-near primitives, 53 text-to-legend pair gaps; 43 no actual paste in 17 reserve refs (includes jumper/spark-gap/thermal alternatives). Reserve qualification only; original archives are not repaired for house style. Fixture dynamic reference replaced with fixed short representative X1 rather than long synthetic Xxxxx, which removes 10 artificial native legend marks from v1 reserved count.

Two added reserved alternatives USB4085-GF-A_GCT_JLC_4L and USB4920-00-A_GCT_JLC_4L: exact one family geometry each, 16 PTH annular flags on 2L (.150 nominal vs .180 limit), 0 other raw/supp flags; 4L raw and supplement zero. Not assigned in both catalogs, no active result change. Compare against eb559d5 reviewed baseline yields exactly 32 new expected 2L markers, 0 removed or other new, 0 unresolved active. User-authorized engineering decision recorded as separate approved Cycle2 baseline; regression self-check PASS_NO_NEW_FINDINGS.

### Reproducibility / negative tests
- Independent full eb559d5 v1 repeated actual imports; start SHA equal, source workbook was edited elsewhere after catalog extraction, so second live run not claimed as source-stable proof. Its raw active signatures and unused deterministic counts were identical. Raw reserved witnesses showed nondeterminism, fixed by comparing only exact physical zero-gap conflicts equivalently and stable per-footprint/side native counts for reserved silk-overlap/mask-bridge plus exact independent geometry fingerprints. Complete raw witnesses retained.
- Exact git-archive snapshot eb559d5 v2 full four configurations hash-stable PASS. Independent second reserved v2 actual rerun on same archive passed against baseline (0 new/removed, hash drift none); active repeat already separately shown stable and current full Cycle2 active import exact same raw/supplement signatures. Reserved v2 repeat uses first v2 active outputs in the combined report, not another active rerun.
- Real synthetic invalid 4-pad fixture caught native .08 SMD copper/.10 annular, mask bridge, line/text silk clipping/overlap and supplemental NPTH .3 drill, slot .4×.7, no paste, narrow silk, explicit mask positive near and text-to-legend pair. Assertions PASS.
- Injecting deliberate new active SOT353 copper-gap .08 test marker into results *copy* returned FAIL with 1 new+1 unresolved. Test not actual library defect.
- run.sh refuses nonempty output (sentinel preserved) and path inside checkout (no directory created), tests PASS.

Full results with all per-shard raw DRC JSON/boards, independent geometry and fixture notes retained in audit working directory drc-gate/{baseline_v2_results,latest_results,baseline_v2_repeat,selftest_v2}. Compact delivery includes tool, profile, source hashes and reports/baselines. Source metadata and KiCad polygon approximation limitations documented in README. Native Altium/CAM/physical mating and production-layout DRC remain mandatory.
