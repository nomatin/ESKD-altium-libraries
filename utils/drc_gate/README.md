# Reproducible Altium footprint DRC regression gate

Read-only gate for ESKD-altium-libraries. The scripts live in the checkout; generated fixtures must be written outside the source checkout. Requires KiCad/pcbnew 10.0.8 (Debian system /usr/bin/python3), the KiCad Arduino_Mega project template, and normal python with openpyxl. kicad-cli must be on PATH. No Altium or MixedSim execution. Tested on actual 25 PcbLib files and both XLSX workbooks.

## Run

From the repository root in Bash. Choose an unused writable output directory on a disk with space for hundreds of MB of fixtures and native JSON. These commands create an isolated output directory; they do not modify library files:

```bash
repo="$PWD"
gate="$repo/utils/drc_gate"
work="$(mktemp -d)"
"$gate/run.sh" "$repo" "$work/results"
python "$gate/test_gate.py" "$work/results/source.json" "$work/selftest"
python "$gate/test_paste_cam.py" "$work/results/source.json" "$work/paste-selftest"
python "$gate/judge.py" "$work/results" "$gate/baseline-cycle3.json.gz"
```

The two selftests can also run without generating the full fixture suite: first create the input inventory using `python "$gate/gate_catalog.py" "$repo" "$work/inventory"`, then use `"$work/inventory/source.json"` in place of the full results inventory. For a deliberate comparison with the historical V3 Cycle 2 baseline, supply its absolute path as the third argument of run.sh; new/removed findings versus Cycle 2 are expected on Cycle 3 files.

Output must be a fresh empty directory outside source checkout; run.sh refuses existing nonempty dirs. The individual Python helpers do not implement this same guard, so use fresh directories outside source for them too. judge.py writes reports into the results directory. Use --collect-only as third argument only to collect data without baseline decision; review before recording. Source SHA256 is checked before/after. The default baseline is the separately reviewed Cycle 3 version; the exact Cycle 2 sources were re-screened with V3 method and retained as reference. Prior method baselines must not be used for comparison. Any new finding, unresolved active finding, profile/method hash mismatch, import/coverage error or capped terminal shard fails the gate. This is a regression PASS, not clean DRC or permission to fabricate. To create a new baseline, use `python "$gate/judge.py" NEW_RESULTS NEW_BASELINE.json.gz --record` only after a human engineering review; it refuses unresolved active findings but does not confer fabrication approval. Never regenerate a baseline automatically to pass a new defect.

## What the gate checks

- Every active and reserved footprint on 2L and 4L fixtures.
- Copper clearance, annular rings, holes/slots, actual mask and paste openings, and silkscreen.
- Deterministic shards avoid the KiCad per-rule marker cap. Source hashes, exact coverage and baseline fingerprints must match.
- No new findings and no unresolved active findings are allowed. Known process exceptions remain visible.

The Altium importer does not reliably convert native courtyard layers to KiCad courtyard layers. Review native Altium geometry, board edges, placement, CAM, routing and actual mechanical fit separately.

## Profile and qualification

profile.json: JLCPCB Standard FR4/1oz/green; separate 2L/4L absolute minima, official [fabrication capabilities](https://jlcpcb.com/capabilities/pcb-capabilities/) checked 26 Dec 2026. SMD different-net clearance .15 mm is separate from general .10/.09 copper. PTH annular min .18/.15; source-specific deviations (GCT/CP2102) remain documented, not resized. JLC .09 mask-to-neighbor-trace and .20 NPTH-to-track are applied to pad geometry conservatively in fixture. Four-layer inner PTH-hole-to-foreign-copper screen .30. Pad-only fixture is not a trace/via-routing or impedance test.

## Evidence

Use `REPORT.md` and `STENCIL_REVIEW.md` for archived measurements. The default approved baseline is `baseline-cycle3.json.gz`. Earlier baselines are historical. The complete [method and original results](https://github.com/nomatin/ESKD-altium-libraries/blob/55294ae1f468070d52b9363a6dd1ee34d4b17281/utils/drc_gate/README.md) remain available.
