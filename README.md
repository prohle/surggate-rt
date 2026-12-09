# SurgGate-RT

**A reproducible QNX-native enforcement prototype for a steerable transcatheter heart-valve exclusion zone and deployment interlock, with measured policy decisions and verifiable evidence.**

QNX Global Hackathon · Category: Robotics & Medical · Bonus target: Best Use of QNX-specific Technologies  
Target: QNX Neutrino 8.0 (`procnto-smp-instr`) in QEMU x86_64 · Toolchain: QNX SDP 8.0, `qcc -Vgcc_ntox86_64`

![Fixture OFF vs ON inside the cut-away beating aortic root on the same QNX 8.0 process](docs/media/02_fixture_before_after.png)

*Simulated anatomy and robotic catheter drive (1 Three.js unit = 1 mm in the aortic-root frame). Left: unfiltered 14F steerable delivery catheter bending into the beating Left Coronary Ostium (LCA) with an unguarded 6.0 atm deployment command. Right: the same frame on the same QNX 8.0 controller process—pull-wire flexion is deflected out of the 6.0 mm ostial exclusion zone along the amber vector (+2.00 mm clearance) and balloon expansion is inhibited (0.0 atm) until coaxial alignment is restored.*

![Coaxial annular seating and approved 6.0 atm bioprosthetic heart-valve deployment](docs/media/06_coaxial_valve_deployed.png)

*Coaxial annular deployment: once centered inside the 24 mm native calcified 3-cusp aortic valve annulus with safe LCA ostium clearance, QNX 8.0 permits 6.0 atm dog-bone balloon inflation to expand the 72-strut cobalt-chromium diamond-lattice bioprosthetic tri-leaflet valve.*

---

## What this is, and what it is not

**Is:** a native QNX 8.0 user-space controller (`qnx/src/surggate_rt.c`) that receives OpenIGTLink v2 frames carrying a measured 3D Left Coronary Ostium (LCA) position and 4-axis robotic steerable transcatheter commands (`flex_pitch_deg`, `flex_yaw_deg`, `insert_mm`, `balloon_cmd_atm`), models distal catheter pose via constant-curvature continuum steerable-catheter kinematics (Webster & Jones, 2010), tracks and predicts LCA ostium motion (constant-gain α–β, +30 ms), solves inverse pull-wire servo angles to keep the valve delivery tip at least **4 mm (ostial hazard radius) + 2 mm (margin)** from both measured and predicted ostium centres, and enforces a **coaxial balloon-deployment safety interlock** (`balloon_safe_atm` clamped to `0.0 atm` off-axis). A QNX supervisor (`qnx/src/surggate_supervisor.c`) monitors the controller and drives a *simulated* CRTK (`Collaborative Robotics Toolkit`) actuator & fast-vent boundary (`cardiac/catheter_plant.py`).

**Is not:** a certified medical device, a hardware-enforced safety relay, a validated biomechanical heart model, or a worst-case execution time (WCET) guarantee. The coronal cut-away heart, 4-axis CRTK robotic catheter carriage (30 ms electromechanical lag), and `/tmp/actuator_state` are simulated, and ostial motion is a **McSharry ECGSYN-driven synthetic trajectory** (ECGSYN models the ECG waveform; the mapping to 3D aortic-root / LCA ostium displacement and Wiggers pressure is our synthetic test signal). In physical hardware, motor stages and balloon solenoids must be reachable *only* through the QNX gate so enforcement cannot be bypassed.

![Architecture and trust boundary](docs/visuals/01_architecture.svg)

---

## Results

All numbers below are produced by scripts in this repository and stored as JSON/trace files under `evidence/` and `benchmarks/results/`.

### Proof 1 — ostial exclusion on the same QNX 8.0 process

Same synthetic aortic-root trajectory (1,000 frames at 10 ms), same QNX 8.0 process, steerable catheter commanded toward the Left Coronary Sinus (`pitch = −34.0°, yaw = +3.5°, insert = +0.5 mm`), toggling only two mode words. *True clearance* = distance from the effective catheter/valve control point to the true LCA ostium position **30 ms later** (matching the 30 ms electromechanical servo time constant) minus the 4 mm ostial radius. Reproduce: `python evaluation/run_fixture_eval.py`.

| Scenario | Mode | Min true clearance | Frames inside ostium | Frames < 2 mm | Position error to future ostium, RMSE / max |
| :--- | :--- | ---: | ---: | ---: | ---: |
| 72 bpm | A: fixture OFF | −2.57 mm | 141 | 916 | 1.86 / 9.67 mm *(α–β)* |
| 72 bpm | B: fixture ON, no prediction | −2.44 mm | 25 | 637 | 1.16 / 5.60 mm *(measured)* |
| 72 bpm | C: fixture ON, α–β +30 ms | −2.44 mm | 25 | **345** | 1.89 / 9.67 mm |
| tachycardia | A: fixture OFF | −1.51 mm | 160 | 961 | 0.98 / 4.72 mm |
| tachycardia | B: fixture ON, no prediction | −0.62 mm | 6 | 661 | 0.76 / 3.43 mm |
| tachycardia | C: fixture ON, α–β +30 ms | −0.62 mm | 6 | **451** | 0.97 / 4.72 mm |

Honest reading:
- The correction cuts LCA ostium intrusions from **141 → 25 frames** (72 bpm) and **160 → 6 frames** (tachycardia), while the coaxial balloon interlock simultaneously clamps `balloon_safe_atm` to `0.0 atm` whenever the catheter is deflected or outside the 4.5 mm coaxial annular corridor. Residual single-frame intrusions during rapid systolic movement are reduced rather than eliminated under a 30 ms actuation delay.
- With fixed gains (`α=0.45, β=0.25`), R-wave velocity overshoot gives larger 30 ms position RMSE than zero-order hold (`1.89` vs `1.16 mm` at 72 bpm), yet enforcing the **union** of measured + predicted 6 mm spheres cuts `< 2 mm` margin breaches nearly in half (**637 → 345** at 72 bpm; **661 → 451** under tachycardia).
- Measured-position enforcement prevents predictor lag from exposing the ostium: in the instantaneous ostium-jump edge case, prediction-only projection leaves the catheter **4.32 mm** from the measured ostium centre (`< 6.0 mm`), whereas dual-sphere enforcement maintains **6.00 mm** (`2.00 mm` clearance).

![Prediction and timing evidence](docs/media/03_prediction_and_timing.png)

### Proof 2 — standalone periodic wake-up benchmark under load

`benchmarks/run_linux_loaded.sh` and the QNX runs write one JSON per run to `benchmarks/results/`; the chart is generated directly from those files. Metric: lateness of wake-ups against an absolute 1 ms schedule; deadline = lateness > 2 ms; 5 runs × 500 samples, 8 CPU hogs.

| Configuration | Policy applied | p99 across runs (min / median / max) | Runs with >2 ms misses |
| :--- | :--- | :--- | :--- |
| QNX `SCHED_FIFO` 62, QEMU guest | yes | 2.8 / 6.8 / 35.2 ms | 5 / 5 |
| QNX default priority, QEMU guest | yes | seconds (hogs share its priority) | 5 / 5 |
| Linux `SCHED_OTHER`, WSL2 native | yes | 7.0 / 10.7 / 11.5 ms | 5 / 5 |
| Linux `SCHED_FIFO` | **no** (no privilege; not escalated) | not a valid result | — |

**This does not show that QNX has lower tail jitter here.** QNX runs inside QEMU on the same busy host that runs Linux natively, so host WSL2 scheduling dominates, and the QNX clock-period change remained ≈1 ms. It is a standalone scheduling benchmark, not a surgical-control WCET and not an apples-to-apples OS comparison; that requires identical bare-metal hardware (for example a Raspberry Pi 5) and a real-time scheduling class on both systems.

Per-frame controller compute time (decode → continuum FK/IK + interlock, same C source): QNX 8.0 emulated in QEMU ≈ 19–27 µs, Linux native ≈ 1 µs (`benchmarks/latest_benchmark.json`). **Linux computes this small control function faster in the current host setup.** SurgGate-RT uses QNX for process isolation, fixed-priority preemption, POSIX resource managers, and microkernel tracing—not arithmetic throughput.

### Proof 3 — controller failure: detection, simulated safe state, restart

SIGKILL injected into the running QNX controller while a client streams valid frames at 100 Hz. All times are QNX `CLOCK_MONOTONIC`, relative to injection (`evidence/fault_recovery.json`; raw console lines in `evidence/fault_console_excerpt.txt`):

| t (ms) | Event |
| ---: | :--- |
| 0.0 | SIGKILL injected into the QNX controller |
| 3.6 | Supervisor detects child exit via `waitpid()` |
| 5.4 | Simulated actuator state → **ESTOP** (CRTK plant locks servo brakes & fast-vents balloon) |
| 56.4 | Respawn after deliberate 50 ms settle |
| 87.5 | Controller process listening (`/dev/surggate/arm` re-attached) |
| 99.1 | First valid frame processed; actuator state returns to **RUN** |

A client sending at 100 Hz observed an **81.9 ms** outage (6 failed requests).

![Fault recovery timeline](docs/media/04_fault_recovery.png)

### Live edge-case suite

`python tests/test_edge_cases.py [port]` — **9/9 pass** on the live QNX 8.0 process and on the Linux build: `NaN` guard, `Inf` guard, `dist == 0` singularity, truncated TCP frame (200 ms `SO_RCVTIMEO`), invalid OpenIGTLink message type, 72→165 bpm arrhythmia, instantaneous ostium jump (measured sphere binds: `6.00 mm` vs `4.32 mm`), stale-gap (`> 0.5 s`) predictor reset, and coaxial balloon deployment interlock (`0.0 atm` off-axis vs `6.0 atm` coaxial).

---

## Run it

```bash
# build (QNX 8.0 via qcc when SDP 8.0 is present, plus Linux gcc builds)
bash qnx/build.sh

# boot QNX Neutrino 8.0 in QEMU with ports forwarded (18944 controller, 18950 supervisor control)
bash qnx/scripts/qemu_run.sh

# inside the QNX guest: supervisor + steerable-TAVR controller
/tmp/surggate_supervisor /tmp/surggate_rt 18944 18950 &

# host: live cut-away aortic-valve & CRTK robotic catheter workstation
python studio/server.py            # http://127.0.0.1:8790
```

The 1600×900 workstation embeds our 8-layer 3D anatomical heart (`studio/heart.html`) with live layer-peel and camera controls, four surgical/fault actions (**Command Ostial Collision**, **Deploy Heart Valve (6 atm)**, **Inject Tachycardia**, **Kill Controller**), three live KPIs (**Min True LCA Ostium Clearance**, **Scheduling Jitter**, **Recovery Time**), and a bottom strip displaying live QNX supervisor events alongside the simulated 4-axis CRTK robotic catheter drive state.

![Live recording-sized 1600×900 workstation](docs/media/05_live_workstation.png)

```bash
python evaluation/run_fixture_eval.py            # Proof 1 -> evidence/fixture_eval.json
python tests/test_edge_cases.py 18944            # 9/9 live edge cases on QNX 8.0
python -m unittest discover -s tests             # unit tests (ODE, IGTL, CRTK plant, QNX gate)
```

## Protocol note (disclosed packing)

Frames are 106-byte OpenIGTLink v2 `TRANSFORM` messages using a disclosed **application-specific packing**: pull-wire pitch/yaw (`deg`) and insertion (`mm`) in body floats `0..2`, controller mode words in floats `3..4` (`fixture_off`, `predict_on`), commanded balloon pressure (`atm`) in float `5`, and measured 3D Left Coronary Ostium coordinates (`mm`) in translation floats `9..11`. The 3×3 block therefore does **not** hold a rigid-body rotation matrix.

## Where the QNX-specific parts are

- `qnx/src/surggate_rt.c` — resource manager `/dev/surggate/arm` (`dispatch_create`, `resmgr_attach`, `iofunc_*`), `SCHED_FIFO` 62 (`62f` in `pidin`), `ClockCycles()` timing, `trace_logf(_NTO_TRACE_USERFIRST, ...)` microkernel trace events, continuum steerable-catheter FK/IK, dual-sphere ostial projection, and coaxial balloon interlock.
- `qnx/src/surggate_supervisor.c` — `waitpid()` supervision, pipe-captured stdout ring buffer, `CLOCK_MONOTONIC` event timeline + `trace_logf` events, simulated `/tmp/actuator_state`, and demo control port (`KILL` / `STATUS`).
- `qnx/src/rt_jitter_bench.c` — standalone periodic wake-up benchmark (`ClockPeriod`, `clock_nanosleep`).
- `qnx/build.sh` & `qnx/Makefile` — `qcc -Vgcc_ntox86_64` build for all three.
- `evidence/surggate.kev` & `evidence/qnx_kernel_trace_excerpt.txt` — QNX 8.0.0 (`procnto-smp-instr`) kernel trace captured on the guest with `/system/bin/tracelogger` and decoded with `traceprinter` (shows `SURGGATE_TAVR ... bal_in=6.0 bal_out=0.0`, `EVT FAULT_INJECT`, and `/dev/surggate/arm` attachment), alongside `evidence/qnx_guest_inspect.txt`.

## Other material

`cardiac/catheter_plant.py` models the simulated 4-axis CRTK robotic catheter carriage (30 ms servo lag, quadrature encoder counts, pull-wire tension, fast-vent solenoid, and CoCr stent radial expansion). `studio/heart.html` renders the 8-layer peelable/cut-away 3D anatomical heart with 5,000 non-Newtonian erythrocytes and the live QNX-driven steerable TAVR assembly in both split Before/After and full-organ interactive modes (`studio/fixture_scene.html` keeps a standalone close-up geometry harness). `blender/render_tavr_or.py` renders an illustrative operating-room scene. `docs/rules.md`, `docs/strategy.md`, `docs/plan.md`, `docs/demo_script_2m50s.md`, and `docs/devpost_submission.md` hold the verified hackathon package.

## License

MIT — see [LICENSE](LICENSE).
