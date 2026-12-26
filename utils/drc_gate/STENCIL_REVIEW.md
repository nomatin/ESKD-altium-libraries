# Cycle 3: independent stencil/mask and drill review

## Rejected paste-margin change (false-positive avoided)

Three reserved generic footprints LSSOP65P640X145-20N, TSSOP65P640X120-14N, TSSOP65P640X120-20N had 54 electrical SMD pad objects with −1.0 mm automatic paste expansion. This **is not a missing stencil aperture**: each pad has an explicit separate F.Paste rectangle. The previous gate intentionally flagged empty automatic aperture separately from actual explicit opening; counting Gerber D03 flashes alone would be incorrect.

Independent parsing of real KiCad F.Paste Gerbers from reserved-connectors3:
- Original: 54 G36/G37 filled regions (20+14+20), 54 windows 1.20×.30 mm, .36 mm² each, 19.44 mm² total; 0 D03 flashes.
- Rejected auto-paste candidate: identical 54 G36 regions, **plus 54 D03 obround flashes** at precisely the existing region centers, 1.3984×.2984 mm. Aperture image is union, not double paste layers: each opening area changes .360000→.400662 mm² (+11.30%), outline length increases 1.20→1.3984 mm.
- Exact generic source MPN/approved stencil ratio absent. Hence no new automatic apertures; preserve manual construction unchanged. The rejected patch was reverted before commit.

V3 gate preserves raw empty-margin evidence and now measures **positive polygon intersection area**, not a bbox or edge touch, and explicit-window coverage; when automatic plus explicit both exist, new marker smd_automatic_and_explicit_paste_overlap with approximate union geometry (scalar paste expansion only, otherwise explicit qualification). Actual Cycle2 targeted verification: 54 expected explicit windows overlap .36 mm² per pad, 63.62% of obround copper; CP2102 EP 3 pad objects have expected separate partial paste geometry (not missing). No suppression of a true missing aperture.

A dedicated synthetic fixture plotted real F.Paste Gerber (3 G36 regions and 1 D03 flash): pad1 manual aperture only .36 mm²; pad2 no actual positive overlap despite a nearby graphics shape; pad3 automatic + manual union .400777 mm² approximate polygon. test_paste_cam.py assertions PASS. Its generated Gerber and cam_test_result.json establish the test distinction.

## Approved mask-only correction

Source SMD SHA f6560d597841e6ec4bb12716be23d25a168d5e3325820ceb795d829ad52ea0b9; mask-only candidate 6c619293683216abf90fad67bd2187b2562a5581e0d7a55cb3c9002242020c12. Independent CFB 771 streams same; exactly LSSOP20 & TSSOP20 Data changed 60 bytes per stream (40 pads ×3). Copper/pin IDs/drill/layer/pad rotation/paste margin/polygon invariant. 54 G36 explicit paste region coordinate polygons exact before/after, 0 D03 flashes both; total19.44mm² unchanged.

Old explicit +.127 mm mask expansion causes merged neighboring openings (negative nominal bridge); before Gerber 18 aperture regions, after 54. Switched two 20-pin patterns to same project rule as sibling TSSOP14. Independent actual open-mask minimum gap old 0→.250007 mm at JLC profile 0 expansion, .150007 at +.05, .100005 at +.075 mm. Mask-only candidate PASS, no change to paste or copper. Project rule >.075 may remove the specified bridge; this is a process qualification caveat, not invariance to arbitrary board rule.

## Approved relay drill

Merged Relay_Tyco_P2 THD file SHA 86d5a21536ef884e6e531d76e8c4ee58f8bedea1d6e172f3fa97bcd5cf3ab99f, matches candidate. 793 CFB streams same, only Relay_Tyco_P2 Data 30 bytes changed. Independent KiCad 10 pads non-drill fields exact. TE AXICOM P2 V23079 p5 top-view diagram 1,3,4,5,6/7,8,9,10,12, 2.54mm pitch, 5.08mm row; recommended drill Ø1.0+0.1. Drill .85→1.0, land Ø1.7 unchanged, nominal annular .35. Unused variant; actual finished-hole tolerance/assembly exact orderable MPN still require qualification. No Altium or MixedSim.
