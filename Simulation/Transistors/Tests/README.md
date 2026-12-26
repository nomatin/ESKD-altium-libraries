# Historical native MOSFET test inputs

The original standalone JSON test decks contain the numerical model parameters at the time of generation. In particular VT0002 BSS138N used old VT_KP and VT_THETA and did not verify the additional 30 mA / 4.5 V RDS(on) maximum. They are historical fixtures, not a way to verify the current catalog simply by rerunning them unchanged.

Current acceptance uses the same stimuli and numerical windows for the original autonomous tests, but resolves actual parameters from each current Excel workbook, and checks additional source conditions:

    python Simulation/recheck_mosfets.py --output /tmp/mosfet.json

The original native reports and inputs remain unchanged. The current external ngspice result is not native MixedSim qualification.
