# SurgGate-RT

**A reproducible QNX-native enforcement prototype for a surgical-instrument exclusion zone, with measured policy decisions and verifiable evidence.**

QNX Global Hackathon · Category: Robotics & Medical · Bonus target: Best Use of QNX-specific Technologies  
Target: QNX Neutrino 8.0 (`procnto-smp-instr`) in QEMU x86_64 · Toolchain: QNX SDP 8.0, `qcc -Vgcc_ntox86_64`

![Fixture OFF vs ON on the same QNX 8.0 process and the same input](docs/media/02_fixture_before_after.png)

*Simulated geometry. Left: the commanded tip applied as-is. Right: the corrected tip returned by the controller. Both panels come from one controller process fed the same frame.*

---

## What this is, and what it is not

**Is:** a native QNX 8.0 user-space controller (`qnx/src/surggate_rt.c`) that receives OpenIGTLink-style frames carrying a measured coronary-vessel position and a commanded 3-DOF instrument pose, tracks and predicts the vessel (constant-gain α–β, +30 ms), and returns a corrected tip that stays at least **4 mm (vessel radius) + 2 mm (margin)** away from both the measured and the predicted vessel centre. A supervisor (`qnx/src/surggate_supervisor.c`) restarts the controller and drives a *simulated* actuator state.

**Is not:** a certified safety function, a hardware-enforced gate, a validated cardiac model, or a worst-case-timing demonstration. Actuator state and instrument geometry are simulated. The coronary motion is a **McSharry ECGSYN-driven synthetic trajectory** (ECGSYN is an ECG model; the mapping to vessel displacement is our own hand-tuned test signal). In a physical deployment the actuator interfaces would have to be reachable *only* through the gate, otherwise the enforcement can be bypassed.

![Architecture and trust boundary](docs/visuals/01_architecture.svg)

---

## Results

All numbers below are produced by scripts in this repository and stored as JSON under `evidence/` and `benchmarks/results/`.

### Proof 1 — the correction, with the fixture toggled on the same process

Same synthetic trajectory (1000 frames at 10 ms), same QNX 8.0 process, only two mode words differ. *True clearance* = distance from the effective tip to the vessel position **30 ms later** (assumed actuation delay) minus the 4 mm vessel radius. Reproduce: `python evaluation/run_fixture_eval.py`.

| Scenario | Mode | Min true clearance | Frames inside vessel | Frames < 2 mm | Position error to future vessel, RMSE / max |
| :--- | :--- | ---: | ---: | ---: | ---: |
| 72 bpm | A: fixture OFF | −3.50 mm | 609 | 915 | 1.93 / 9.89 mm *(α–β)* |
| 72 bpm | B: fixture ON, no prediction | −2.81 mm | 35 | 534 | 1.21 / 5.63 mm *(measured)* |
| 72 bpm | C: fixture ON, α–β +30 ms | −2.81 mm | 35 | 409 | 1.93 / 9.89 mm |
| tachycardia | A: fixture OFF | −3.30 mm | 614 | 987 | 1.03 / 4.77 mm |
| tachycardia | B: fixture ON, no prediction | −0.88 mm | 12 | 537 | 0.90 / 3.38 mm |
| tachycardia | C: fixture ON, α–β +30 ms | −0.88 mm | 12 | 471 | 1.04 / 4.77 mm |

Honest reading:
- The correction cuts intrusion from ~610 frames to 12–35 frames, but **does not eliminate it** when the vessel keeps moving during a 30 ms actuation delay.
- The α–β predictor, with the current fixed gains, has a **larger** position error than simply using the measured position (1.93 vs 1.21 mm RMSE at 72 bpm). Its measurable benefit here is fewer frames inside the 2 mm margin (534 → 409 and 537 → 471), because the exclusion zone is enforced around both centres.
- Measured-position enforcement matters: in the vessel-jump edge case, correcting against the prediction alone would leave the tip 4.22 mm from the measured centre (inside the 6 mm volume); the controller instead returns 6.00 mm.

![Prediction and timing evidence](docs/media/03_prediction_and_timing.png)

### Proof 2 — standalone periodic wake-up benchmark under load

`benchmarks/run_linux_loaded.sh` and the QNX runs write one JSON per run to `benchmarks/results/`; the chart is generated from those files. Metric: lateness of wake-ups against an absolute 1 ms schedule; deadline = lateness > 2 ms; 5 runs × 500 samples, 8 CPU hogs.

| Configuration | Policy applied | p99 across runs (min / median / max) | Runs with >2 ms misses |
| :--- | :--- | :--- | :--- |
| QNX `SCHED_FIFO` 62, QEMU guest | yes | 2.8 / 6.8 / 35.2 ms | 5 / 5 |
| QNX default priority, QEMU guest | yes | seconds (hogs share its priority) | 5 / 5 |
| Linux `SCHED_OTHER`, WSL2 native | yes | 7.0 / 10.7 / 11.5 ms | 5 / 5 |
| Linux `SCHED_FIFO` | **no** (no privilege; not escalated) | not a valid result | — |

**This does not show that QNX has lower jitter here.** QNX runs inside QEMU on the same busy host that runs Linux natively, so host scheduling dominates, and the QNX clock-period change did not take effect (tick stayed ≈1 ms). It is a standalone scheduling benchmark, not a surgical-control WCET and not an apples-to-apples OS comparison; that needs identical hardware (for example a Raspberry Pi 5) and a real-time class on both systems.

Per-frame controller compute time (decode → correction, same C source): QNX 8.0 emulated in QEMU ≈ 19 µs p50, Linux native ≈ 1 µs p50 (`benchmarks/latest_benchmark.json`). **Linux computes this small control function faster in the current host setup.** SurgGate-RT uses QNX for its real-time scheduling and process architecture; arithmetic speed is not the claim.

### Proof 3 — controller failure: detection, simulated safe state, restart

SIGKILL injected into the running QNX controller while a client streams valid frames at 100 Hz. All times are QNX `CLOCK_MONOTONIC`, relative to the injection (`evidence/fault_recovery.json`; raw console lines in `evidence/fault_console_excerpt.txt`):

| t (ms) | Event |
| ---: | :--- |
| 0.0 | SIGKILL injected into the controller |
| 3.6 | Supervisor detects the exit |
| 5.4 | Simulated actuator state → **ESTOP** |
| 56.4 | Respawn (after a deliberate 50 ms settle) |
| 87.5 | Controller process up |
| 99.1 | First valid frame processed; actuator state returns to RUN |

A client sending at 100 Hz saw an **81.9 ms** outage (6 failed requests). The actuator is a state file, not a relay; this is process supervision with a held safe-state flag.

![Fault recovery timeline](docs/media/04_fault_recovery.png)

### Live edge-case suite

`python tests/test_edge_cases.py [port]` — 8/8 pass on the QNX 8.0 process and on the Linux build: NaN, Inf, `dist == 0` singularity, truncated frame (200 ms receive timeout), invalid message type, 72→165 bpm arrhythmia, vessel jump (measured position binds), stale-gap predictor reset.

---

## Run it

```bash
# build (QNX 8.0 via qcc when the SDP environment is present, plus Linux gcc builds)
bash qnx/build.sh

# boot the QNX 8.0 image in QEMU with the ports forwarded (18944 controller, 18950 supervisor control)
bash qnx/scripts/qemu_run.sh

# inside the QNX guest: supervisor + controller (control port 18950 is a demo/test hook, not a safety path)
/tmp/surggate_supervisor /tmp/surggate_rt 18944 18950 &

# host: the workstation
python studio/server.py            # http://127.0.0.1:8790
```

The workstation has three actions and three KPIs: **Command Collision** (sends the commanded tip into the moving no-cut zone), **Inject Tachycardia** (72 → ~165 bpm synthetic rhythm), **Kill Controller** (SIGKILL on the QNX process through the supervisor); **minimum true clearance** (fixture off vs on, measured against the vessel 30 ms later), **scheduling jitter** (p99 / max from the stored benchmark artifacts) and **recovery time** (SIGKILL to listening and to first valid frame). A strip at the bottom shows the supervisor's live console lines and the simulated actuator state.

![Live recording-sized 1600×900 workstation](docs/media/05_live_workstation.png)

```bash
python evaluation/run_fixture_eval.py            # Proof 1 -> evidence/fixture_eval.json
python tests/test_edge_cases.py 18944            # live edge cases
python -m unittest discover -s tests             # unit tests
```

QNX SDP 8.0 is required to reproduce the QNX runs.

## Protocol note (disclosed packing)

Frames are 106-byte OpenIGTLink v2 `TRANSFORM` messages with an **application-specific packing**: joint commands in body floats 0–2, controller mode words in floats 3–4 (fixture-off flag, predictor on/off), and the measured vessel position in the translation column. The rotation block therefore does **not** hold a valid rotation. The header timestamp carries the acquisition time of the measurement.

## Where the QNX-specific parts are

- `qnx/src/surggate_rt.c` — resource manager `/dev/surggate/arm` (`dispatch_create`, `resmgr_attach`, `iofunc_*`), `SCHED_FIFO` 62 (`62f` in `pidin`), `ClockCycles()` timing, `trace_logf(_NTO_TRACE_USERFIRST, ...)` kernel trace events, process-local alpha-beta tracker and exclusion-zone projection.
- `qnx/src/surggate_supervisor.c` — `waitpid()` supervision, controller stdout captured through a pipe, `CLOCK_MONOTONIC` event log + `trace_logf` user trace events, simulated actuator state, and a demo control port (`KILL` / `STATUS`).
- `qnx/src/rt_jitter_bench.c` — standalone periodic benchmark (`ClockPeriod`, `clock_nanosleep`).
- `qnx/build.sh` & `qnx/Makefile` — `qcc -Vgcc_ntox86_64` build for all three.
- `evidence/surggate.kev` & `evidence/qnx_kernel_trace_excerpt.txt` — 4-second QNX 8.0.0 (`procnto-smp-instr`) kernel trace captured on the guest with `/system/bin/tracelogger` and decoded with `traceprinter` (shows `KER_CALL :SIGNAL_KILL/26`, `USREVENT` deflection/fault markers, and `/dev/surggate/arm` path-manager attachment), alongside `evidence/qnx_guest_inspect.txt` (`uname -a`, `cat /dev/surggate/arm`, `pidin` thread states).

## Other material

`studio/index.html` is the recording-sized workstation (large text, labels on, no voice). `studio/advanced.html` keeps the earlier anatomical TAVR/dissection view for reference; its animation is scripted in the browser and is **not** driven by the controller, and its sensor-pin table lists planned interfaces that are not implemented. `blender/render_tavr_or.py` renders an illustrative operating-room scene. `docs/rules.md` records the official hackathon rules digest.

## License

MIT — see [LICENSE](LICENSE).
