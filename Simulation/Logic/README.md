# 74HC1G08GW — simplified AND gate model

The model is a behavioral approximation at 25 °C, 2–6 V supply; not an original manufacturer model. The physical pin order remains 1=B, 2=A, 3=GND, 4=Y, 5=VCC. Real input protection, output current limiting, dynamic supply power, temperature dependence and propagation delay dependence on load/supply are not modeled.

The model uses its own ground pin (internally VSS_LOCAL), not global node 0. [Portable test](../recheck_local_ground.py) · [Results](../Validation/local_ground_recheck_cycle2.json).
