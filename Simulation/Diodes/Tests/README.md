# Historical native test inputs

The existing JSON files in this directory reproduce the original test fixtures. They are kept with the corresponding historical reports and are not the release gate for the current model revisions.

- VD0088–VD0091 and VD0117–VD0128: corrected BZT52 test-current conditions are documented in the parent README; old generic temperature/rdif inputs are historical.
- The file extended_es_recovery_VD0017.json uses a 100 Ω fixture that exceeds the ES1A 50 V repetitive reverse rating. It is not a valid new acceptance test. The ES1A…J historical JSON inputs were not rewritten; the current model has revised TT values.

Run the fresh external tests from the library root:

    python Simulation/recheck_zeners_source.py --output /tmp/zeners.json
    python Simulation/recheck_diodes_static.py --output /tmp/diodes.json
    python Simulation/recheck_fast_diodes.py --output /tmp/fast.json
    python Simulation/recheck_es1_recovery.py --output /tmp/es1.json

The new recovery test uses a validated 25 Ω nominal fixture and 10/40 Ω sensitivity, while checking the actual reverse voltage. Old native MixedSim reports remain historical; these external tests are not new native Altium evidence.
