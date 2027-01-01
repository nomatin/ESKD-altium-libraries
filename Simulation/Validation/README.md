# External SPICE regression / Внешние проверки SPICE

The published reports record execution on ngspice 44.2. These checks are independent of Altium; no MixedSim run is needed. The current model assumptions are indexed in [SIMULATION_ASSUMPTIONS.md](../README.md).

## Repeat the cycle 3/4 tests

Run from the root of a clean library checkout. Prerequisites: Python 3 (3.11 or later recommended), ngspice CLI on PATH, Python openpyxl for catalog-based tests, and Poppler pdftotext for the direct zener source-table parser. The KiCad Windows DLL alone is not the ngspice CLI. Install the Python requirements with `python -m pip install -r utils/requirements-qa.txt` in a virtual environment. Check `ngspice --version`; the recorded numerical results refer to 44.2. All nine scripts expose `--ngspice` to select an alternate executable; the zener script also accepts `--pdf-to-text`.

The following shell example creates a fresh directory outside the repository. On Windows choose an equivalent new writable directory and replace the shell variable with its path. Every script exits nonzero on failed required checks. Do not select an existing archived report as an output: several scripts write directly to the chosen path and will overwrite an existing file. Run without candidate model or baseline overrides when verifying the checkout.

```bash
set -e
out="$(mktemp -d)"
python Simulation/recheck_zeners_source.py --output "$out/zeners.json"
python Simulation/recheck_diodes_static.py --output "$out/diodes.json"
python Simulation/recheck_fast_diodes.py --output "$out/fast.json"
python Simulation/recheck_es1_recovery.py --output "$out/es1.json"
python Simulation/recheck_mosfets.py --output "$out/mosfet.json"
python Simulation/recheck_leds.py --output "$out/led.json"
python Simulation/recheck_ferrites.py --output "$out/ferrites.json"
python Simulation/recheck_adum3160.py --output "$out/adum.json"
python Simulation/recheck_f0505xt.py --output "$out/f0505.json"
```

| Report | Required checks on cycle 4 |
|---|---:|
| [Zeners, source criteria](zener_source_cycle3.json) | 1267 |
| [Diodes, static](diodes_static_cycle3.json) | 186 |
| [Fast diodes](fast_diodes_cycle3.json) | 7 |
| [ES1 recovery](es1_recovery_cycle3.json) | 27 |
| [MOSFET](mosfet_regression_cycle3.json) | 200 |
| [LED](leds_cycle3.json) | 240 |
| [Ferrites](ferrites_cycle3.json) | 101 |
| [ADuM3160](adum3160_cycle3.json) | 108 |
| [F0505XT](f0505xt_cycle3.json) | 28 |
| **Total** | **2164** |

The linked JSON files are cycle 3 evidence; [cycle 4 acceptance](https://github.com/nomatin/ESKD-altium-libraries/blob/65794b7c65141cbf27a7f75518c55f1a78ab5a50/QA/2026-12-26/cycle4/ACCEPTANCE.md) and its [machine-readable ledger](https://github.com/nomatin/ESKD-altium-libraries/blob/65794b7c65141cbf27a7f75518c55f1a78ab5a50/QA/2026-12-26/cycle4/acceptance.json) record the repeat on the committed snapshot. The ES1 100 Ω historical fixture for VD0017 is deliberately excluded from PASS because its reverse voltage is beyond the device rating. Only six other historical 100 Ω cases are included. LED and ADuM use PSpice compatibility for external ngspice. Reports are behavioral numerical/source-criteria checks, not hardware measurements, native Altium/MixedSim qualification or a model of every datasheet feature.

## Other portable regressions

Separate earlier checks, not additional entries in the 2164 total. Use the same new output directory convention.

```bash
python Simulation/recheck_catalog_passives.py --output "$out/passives.json"
python Simulation/recheck_local_ground.py --output "$out/local-ground.json"
python Simulation/Regulators/Tests/recheck_ldk_cli.py --out-dir "$out/ldk"
python Simulation/Regulators/Tests/recheck_tlv_cli.py --output "$out/tlv.json"
python Simulation/Crystals/tests/recheck_catalog.py --out "$out/crystals.json"
```

Evidence: [passives](passives_catalog_recheck_cycle2.json), [local ground](local_ground_recheck_cycle2.json), [LDK](../Regulators/Results/ldk_cli_ground_fix_cycle2.json), [TLV](../Regulators/Results/tlv_cli_ground_fix_cycle2.json), [crystals](../Crystals/tests/validation_catalog_2026-12-26.json).

## Archived native evidence

Family READMEs describe original Altium MixedSim runs and their original criteria. Native NSX/SDF, JSON and logs may contain paths from the original Windows machine. The external add-on Spice Tester / Spice Sifter is not installed by this repository. Historical Windows DLL scripts and test runners can write to tracked test fixtures/results; use only a disposable checkout for historical reproduction and do not replace archived evidence. A native test runner is not an implicit authorization to run Altium; avoid native simulation if it is prohibited for the review. Some original vendor comparison fixtures need separately obtained files excluded from Git; see the family README and [third-party notices](../../THIRD_PARTY_NOTICES.md).
