# Checking the 30 ms command claim

**Scope.** A point held fixed at a verified catheter command in the bundled replay. We do not certify a moving catheter, a swept tool, tissue deformation, clinical accuracy, actuator tracking, clock synchronization or a deadline. A stalled stream can exceed the 30 ms horizon before its separate timeout. The replay result is conditional on the actual input following this model. A device name cannot establish that condition.

For the separate whole-cycle policy, the extended hold calculation and an actual short-history counterexample to extrapolating a 30 ms calculation, see [the decision lab methods](decision-lab.md).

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

## Continuous certificate for the actual returned commands

A separate isolated QNX 8.0 capture contains [all 12,000 JSON replies and the certificate](../evidence/commands/). Recompute it offline with Python 3.11 or later using only the standard library.

```sh
python3 evaluation/certify_commands.py --check
python3 evaluation/certify_commands.py evidence/commands/repeat --check
python3 evaluation/test_certificate.py
```

For a new isolated capture, use `QNX_CAPTURE=1 bash qnx/scripts/run-target.sh` with the [codelab prerequisites](codelab.md). This mode runs only the paired replay and certificate. Run the default command separately for watchdog and fault tests. The original capture used revision 774a5e3 with a host verification script modified to run the recorder alone. The [build and source hashes](../evidence/commands/sha256.txt) match the main QNX evidence, including both guest executables. The recorded request digests identify the two byte streams. Compression timestamps, frame latency and other telemetry can change between runs.

A [second disposable guest](../evidence/commands/repeat/) produced identical request digests, counts, limiting frames and minimum enclosures. Across both completed runs the verifier checked 23,984 RUN replies and 16 holds. These repeat the same inputs. They provide evidence of reproducibility without increasing trajectory diversity.

Each row below covers 3,000 replies, including two holds and 2,998 RUN commands. The interval encloses the **minimum** surface clearance over every accepted point and every instant from its assigned replay time through 30 ms later. Values are represented in mm. The narrow interval expresses arithmetic precision for the specified formulas. It says nothing about physical measurement accuracy.

| Speed | Prediction | Requests missing at a knot | Minimum enclosure | Limiting frame within rate, from zero |
| --- | --- | ---: | --- | ---: |
| 1× | Off | 915 | [3.749847, 3.749848] | 506 |
| 1× | On | 915 | [3.749847, 3.749848] | 506 |
| 2× | Off | 960 | [2.176849, 2.176850] | 503 |
| 2× | On | 960 | [3.492727, 3.492728] | 501 |

At 2× the improvement is at least **3.492727 − 2.176850 = 1.315877 mm**. This uses the upper endpoint for the control minimum. Subtracting two lower bounds alone would be insufficient. The 1× results establish no positive improvement.

### Why the check covers time between samples

1. [The verifier](../evaluation/certify_commands.py) reads the joint decimals as exact rational numbers. It checks consecutive frame IDs, command order, fixture and prediction flags, and measured center coordinates within 0.00001 mm of the specified phase. Held commands have zero inflation and are excluded from RUN geometry. The verifier separately recomputes raw misses at the knots.
2. For pitch and yaw in radians x and y, write q = x² + y² and θ = √q. At insertion h, set A = 26(1 − cos θ)/q + h sin θ/θ. The ideal tip is (xA, yA, 32 − 26 sin θ/θ − h cos θ). The straight branch for θ below 0.000001 uses (0, 0, 6 − h). The checker reconstructs these coordinates without using the reported clearance. It cross-checks the reported tip to 0.000001 mm per axis.
3. The interval implementation rounds outward on an integer grid of 10⁻²⁴. Machin’s identity π = 16 atan(1/5) − 4 atan(1/239) and alternating rational series bound π. Cubing both ends checks each proposed radius bin of width 10⁻¹⁰ mm. The three trigonometric series in q use 16 terms. For offsets j = 0, 1, 2 the absolute remainder is at most 4¹⁶/(32+j)! because q ≤ 4 and omitted terms decrease. The checker rejects ambiguous branches and out-of-range inputs.
4. Volume interpolates linearly between knots. Radius increases with volume, so the center stays on the line segment covered by the extreme radii of the window, including wraparound. For tip offset w from the baseline and unit direction e, the squared distance at scalar displacement u is ‖w‖² − 2u(w·e) + u². Its minimum occurs at w·e clamped to the segment. Projecting onto an outward enclosure of that segment gives a conservative lower bound. The distance to any actual knot supplies an upper bound. Integer square roots round the final bounds outward.
5. Every RUN lower bound on squared center distance must reach 36 mm², equivalent to a surface clearance of 2 mm for this 4 mm sphere. Negative controls exercise an interior projection, an out-of-domain angle, broken frame numbering, phase mismatch and a self-consistent tip inside the margin.

This is a reproducible numerical certificate for the **serialized commands** at the assigned replay phases. It avoids the general argument's 0.0001 mm allowance for those specific decimals. The checker, Python arithmetic, capture provenance and model definitions remain trusted. There is no machine-checked proof of the C implementation, network delivery, physical tracking, unseen inputs, or real-time scheduling. Replay time comes from the input timestamps. Packets are sent as fast as replies arrive.

### Sensitivity and unsuccessful runs

A [separate Python 3.11 regeneration](../evidence/commands/regenerated.csv) with the pinned dependencies yielded a different CSV hash. Maximum absolute LV volume difference was 0.001469 mL rounded up, equivalent to a maximum center difference below 0.000141 mm across corresponding knots. That exceeds the illustrative 0.0001 mm allowance for arithmetic and transport. Regeneration changes the input curve and requires a new certificate. The checked input hash is recorded in [certificate.json](../evidence/commands/certificate.json).

One additional full-suite attempt encountered INPUT_TIMEOUT before the freeze precondition. A first isolated recording lost the connection after two replies. A later repeat disconnected after 9,490 replies. The cause of those disconnects is unresolved. Both complete runs started from fresh guests without combining partial captures. The studio rehearsal also showed unplanned watchdog trips under host load. The two archived ten-freeze series describe those completed trials only. They cannot establish a population success rate or worst-case response time.
