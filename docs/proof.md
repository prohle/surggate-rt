# Checking the 30 ms command claim

**Scope.** A point held fixed at a verified catheter command in the bundled replay. We do not certify a moving catheter, a swept tool, tissue deformation, clinical accuracy, actuator tracking, clock synchronization or a deadline. A stalled stream can exceed the 30 ms horizon before its separate timeout. The replay result is conditional on the actual input following this model. A device name cannot establish that condition.

## Source and assumptions

[ModularCirc 0.3.0](https://pypi.org/project/ModularCirc/0.3.0/) from the [Alan Turing Institute](https://github.com/alan-turing-institute/ModularCirc) supplies the Naghavi 0D circulation model. See [upstream MIT notice](../cardiac/ModularCirc-LICENSE). Generate on Python 3.11 in an isolated environment with `pip install -r cardiac/requirements.txt` and `python cardiac/generate.py`. The shipped CSV is the evidence input. Recheck the certificate after regeneration, as numerical solvers can differ.

Default parameters, BDF, 1 ms solver output grid, 1 s period, up to 30 cycles. The reference run converged after 7 cycles. We sampled the last complete cycle every 10 ms. The previous-to-last maximum absolute differences at those knots were 0.157 mL for LV volume, 0.437 mmHg for LV pressure and 0.650 mmHg for aortic pressure (rounded up). LV volume ranged from 52.21 to 100.88 mL. The pressure curves are model outputs. Flow divided by peak flow drives an illustrative valve fraction. The ECG overlay is a separate synthetic signal. Double speed is time compression, not a disease model.

## Derivation

Let V be the cyclic piecewise-linear interpolation of v_lv in mL. A sphere with equal volume in cubic millimeters has radius

$$r(V)=(750 V/\pi)^{1/3}.$$

We choose the synthetic center in mm as

$$c(V)=(-11,0,10)+(-0.8,0,0.6)[r(V)-r(75)].$$

The direction has norm one. Thus displacement equals absolute radius change. The axis, baseline, ostium radius 4 mm and margin 2 mm are test parameters. The simulator does not supply patient anatomy.

Over 30 ms at any forward replay rate up to 2×, phase advances at most 60 ms. [The interval test](../tests/test_replay.py) divides the cycle into 10,000 cells of 0.1 ms. Every such interval with arbitrary start lies inside 601 consecutive cells, including across wrap. Linear volume and monotone cube root place every radius between the endpoint extrema of its cell. For each endpoint the test proves its radius lies between k and k+1 units of 0.00001 mm by cubing both bounds with exact fractions enclosing π. A float proposes k but cannot authorize it. The largest span of any 602 consecutive endpoints, with rounding outward, is **3.62232 mm**.

For an accepted SG_NAGHAVI output y, the C gate runs forward kinematics again after inverse kinematics and checks both measured and predicted distances. The measured-center threshold is at least 9.63 mm. Allow 0.0001 mm combined numerical and transport discrepancy between the checked quantities and the ideal command and center. This is an explicit assumption, not a machine-code floating-point proof. In the replay the independent host requires reconstructed position agreement within 0.000001 mm and recomputes the measured distance.

By the reverse triangle inequality the clearance for every time u in the window is at least

$$\|y-c(t+u)\|-4 \ge 9.63-0.0001-3.62232-4 = 2.00758\;\mathrm{mm}.$$

The predictor can be wrong without invalidating this calculation. Its adaptive buffers are heuristic. The iterative projection need not converge. An unsuccessful post-check withholds RUN. Never infer the same guarantee for a different waveform, arbitrary packet stream, CBF stability, a patient or the lagged plant.

## Evidence protocol

[Verifier](../evaluation/verify_replay.py) sends 3,000 frames per rate over TCP, alternating fixed nominal and collision poses every 500 frames with inflation requested. It computes positions from the returned joints using independent Python kinematics. It counts raw commands with any sampled margin miss and separately checks RUN outputs, including intermediate 10 ms knots. The report's minimum is a sampled value. The inequality above covers the continuum. The forecast metric compares the prediction with the replay 30 ms later. Its baseline holds the last measurement constant. These repeating cycles are a regression challenge and cannot establish generalization. Source hashes use LF line endings.
