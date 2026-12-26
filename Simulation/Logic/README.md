# 74HC1G08GW — simplified AND gate model

The model is a behavioral approximation at 25 °C, 2–6 V supply; not an original manufacturer model. The physical pin order remains 1=B, 2=A, 3=GND, 4=Y, 5=VCC. Real input protection, output current limiting, dynamic supply power, temperature dependence and propagation delay dependence on load/supply are not modeled.

Cycle 2 fixes actual global-reference dependence: the original input threshold, pull-down and output buffer referred to SPICE node 0 instead of the model ground pin. ngspice also treats formal node GND as global 0, so that pin is now named VSS_LOCAL internally. Catalogue model name, pin order, parameters and component mapping are unchanged. Output reference is now translation-invariant with local supply and ground, as established by [external ngspice 44.2 regression](../Validation/local_ground_recheck_cycle2.json), 16 truth-table states × 4 offsets (−3, 0, +2, +5 V). No native Altium rerun, no physical measurements; exact logic thresholds or supply current accuracy are outside these tests.

[Portable test](../recheck_local_ground.py).
