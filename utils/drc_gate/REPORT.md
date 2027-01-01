# Cycle 3: independent DRC and stencil review

Read-only actual KiCad 10.0.8 import, exact Cycle 2 (`d3638ab`) frozen sources re-run with V3 method, and separately frozen final Cycle 3. JLC Standard FR4/1oz/green 2L/4L profile. No Altium or MixedSim simulation.

| Scope | Footprints/pads | Cycle 2 V3 raw | Cycle 3 raw | Delta |
|---|---:|---:|---:|---:|
| Active 2L |444/9174|7468|7468|0|
| Active 4L |444/9174|7466|7466|0|
| Reserved 2L |346/2679|1070|1034|−36|
| Reserved 4L |346/2679|1008|972|−36|

790/790 imported on each layer configuration; 93+93+24+24=234 uncapped fixture shards. No import/coverage issues or cross-footprint conflicts. All 27 source file hashes match the final snapshot and main working checkout after run. Main source changed only these four inputs since Cycle 2: SMD `ad88c32cac97`, THD `bd4f76fe0df9`, ESKD workbook `76d02baeca0f`, IEC workbook `c8ecbd5803e0`. Exact hashes in cycle3_source.json. Source library model/3D checks are distinct from this pad fixture.

## Active

Zero new fingerprints and zero unresolved active findings. All 444 active footprint identities, 9,174 pads, and 16,668 silk primitives unchanged. Raw 7402 padstack flags per layer are the intentional empty-stencil/covered net-tie cases; other raw 34/32 GCT annular, 8 GCT near-NPTH clearance, 24 manufacturer CP2102 exact mask gaps remain. V3 still finds no new functional SMD copper gap, near-silk-open-mask, or absent active SMT aperture. CP2102 has three separately screened EP pad objects with intended manual apertures. NetTie2/testpoint3 absent paste intentional. NPTH widths and slot ratios remain documented manufacturer process exceptions. This is not a clean DRC or actual PCB qualification.

## Reserved corrections, each layer configuration

- LSSOP65P640X145-20N and TSSOP65P640X120-20N: 18+18 native mask bridges removed and 18+18 independently screened opening gaps removed, mask expansion nominal board rule 0, near-silk count −1 on LSSOP.
- DO-214AC: 10 thin strokes and 8 near-mask clearance findings removed.
- QFN50P400X400X80-25N, QFN50P500X500X100-32N, QFN50P500X500X100-33N, QFN50P500X500X80-33N: 9 thin strokes each removed, and 8 near-mask findings removed each on all except -32N.
- 40P_PCB_SOCKET_BRD_MNT: two incorrect silkscreen labels 49/50 became 39/40 at exact same anchors. Existing .762 mm text height and .127 mm ink still below 1.0/.15 screen; legend gap for object 16 actually improves from .083 to .120 mm but still below .15. Nine old fingerprints replaced by nine new per layer solely because corrected text content or measured gap changed. No physical regression. Reviewer and root explicitly accepted this known reserved style residual for baseline; no active mapping added.

Strict compare against Cycle 2 V3 yielded FAIL (18 new, 320 removed), correctly requiring review: 18 are replacements in 40P, the other 302 removed are real screen reductions across both layers (151 each). Native shorting_items vs zero-distance clearance witness categories shifted 1 on 2L and 3 on 4L; identity/physical pair canonicalization shows no additional defect. All native witnesses retained. Exact machine delta in latest_vs_cycle2_v3.json and delta_grouped.json. After approval, separate Cycle 3 baseline recorded; self-check PASS_NO_NEW_FINDINGS; prior baseline unchanged.

## Stencil review and method V3

Real source stencil of 54 pads had 54 G36/G37 polygon flashes/regions, NOT absence of paste. D03-only counting falsely diagnosed them missing. Adding automatic apertures would grow the union area about +11.3%, contrary to original source construction. Reverted candidate paste changes; final mask-only correction preserved all existing stencil regions. Independent actual Gerber before/after comparison yielded 54 identical regions (0 flashes, 19.44 mm² total), mask opening count 18→54. At board rule +.050, a .150007 mm gap survives; at +.075, .100005 mm gap survives. Final rule expansion >.075 mm may reintroduce mask bridges and requires production DRC. See STENCIL_REVIEW.md.

V3 gate uses positive polygon intersection area and explicit paste window classification, preserves raw empty margin and separately flags tiny/mixed aperture cases. 54 manual windows correctly distinguished from missing stencil. Synthetic real Gerber test verifies three regions and one D03; separate pad with no overlapping polygon fails. Baseline Cycle 2 re-generated from exact frozen sources, not compared to incompatible V2; V2 baseline rejected by method hash. Synthetic geometry assertions and exact Cycle 2 V3 repeat pass. 4 reserved archive CP/QFN mixed auto+manual windows and two tiny-overlap generic QFN pads remain qualification findings, not new active findings. No DRC suppression changed to hide them.

## Deliverable

Gate scripts, profile, source SHA reports, both V3 reviewed baselines, synthetic CAM and negative-test evidence and machine comparison included. Complete raw per-shard JSON, boards and geometry were generated in the original audit working directories (not shipped; regenerate to obtain them) `cycle2_v3_reference`, `latest_results`, `selftest_v3`, `paste_test_final`. Use `run.sh` on a fresh output directory for a new candidate. Native Altium/CAM and actual fabrication/PCB/mating/3D fit remain separate engineering verification. The subsequent [Cycle 4 acceptance](https://github.com/nomatin/ESKD-altium-libraries/blob/65794b7c65141cbf27a7f75518c55f1a78ab5a50/QA/2026-12-26/cycle4/ACCEPTANCE.md) rechecked the identical committed input hashes and regression comparison; it did not claim a second full DRC run. Archive reserve footprints are not released merely because their findings are tolerated in a reviewed regression baseline.
