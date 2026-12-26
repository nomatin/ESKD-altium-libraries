# Cycle 3 external SPICE regression

The published reports record execution on ngspice 44.2. Run from repository root with ngspice installed; Python openpyxl is required for catalog-based tests, and Poppler pdftotext is required by the direct zener source-table parser. Every script exits nonzero on failed required checks. They do not update original models, Excel files or archived results. Output can be any new local path.

    python Simulation/recheck_zeners_source.py --output /tmp/zeners.json
    python Simulation/recheck_diodes_static.py --output /tmp/diodes.json
    python Simulation/recheck_fast_diodes.py --output /tmp/fast.json
    python Simulation/recheck_es1_recovery.py --output /tmp/es1.json
    python Simulation/recheck_mosfets.py --output /tmp/mosfet.json
    python Simulation/recheck_leds.py --output /tmp/led.json
    python Simulation/recheck_ferrites.py --output /tmp/ferrites.json
    python Simulation/recheck_adum3160.py --output /tmp/adum.json
    python Simulation/recheck_f0505xt.py --output /tmp/f0505.json

The ES1 100 Ω historical fixture for VD0017 is deliberately excluded from PASS because its reverse voltage is beyond the device rating. Only six other historical 100 Ω cases are included. LED and ADuM use PSpice compatibility for external ngspice. Reports are behavioral numerical/source-criteria checks, not hardware measurements, native Altium/MixedSim qualification or a model of every datasheet feature.
