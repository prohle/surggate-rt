# SurgGate-RT

**A reproducible QNX 8.0 Simplex safety-gate prototype for AI-assisted steerable transcatheter heart-valve surgery, enforcing a quasi-periodic Control Barrier Function (CBF) coronary exclusion envelope, coaxial deployment interlock, and priority-63 kernel-pulse dead-man watchdog.**

QNX Global Hackathon · Category: Robotics & Medical · Bonus target: Best Use of QNX-specific Technologies  
Target: QNX Neutrino 8.0 (`procnto-smp-instr`) in QEMU x86_64 · Toolchain: QNX SDP 8.0, `qcc -Vgcc_ntox86_64`

![Fixture OFF vs ON inside the cut-away beating aortic root on the same QNX 8.0 process](docs/media/02_fixture_before_after.png)

*Simulated anatomy, upstream AI visual-servoing policy, and 4-axis CRTK catheter drive (1 Three.js unit scaled 1:1 to the millimeter aortic-root frame). Left: under simulated fluoroscopy contrast washout (0.14 SNR), the untrusted AI planner hallucinates calcified Left Coronary Cusp brightness as the annulus, steering the 14F delivery sheath (−33.9°) into the beating Left Coronary Ostium (LCA, −1.25 mm) with an unguarded 6.0 atm balloon command. Right: the identical frame on the same QNX 8.0 process—pull-wire flexion is deflected out of the 7.6 mm CBF ostial envelope along the 3D amber vector (+3.25 mm clearance) and balloon inflation is inhibited (0.0 atm, vented).*

![Coaxial annular seating and approved 6.0 atm bioprosthetic heart-valve deployment](docs/media/06_coaxial_valve_deployed.png)

*Coaxial annular deployment: once centered inside the 24 mm native calcified 3-cusp aortic valve annulus (+12.11 mm LCA clearance), QNX 8.0 releases the deployment interlock, permitting 6.0 atm dog-bone balloon inflation to expand the 72-strut cobalt-chromium diamond-lattice bioprosthetic tri-leaflet valve.*

---

## What this is, and what it is not

**Is:** a native QNX Neutrino 8.0 **Simplex safety gate** consisting of two isolated real-time processes:
1. **`qnx/src/surggate_rt.c` (`SCHED_FIFO` priority 62, `/dev/surggate/arm` Resource Manager):** consumes persistent 106-byte OpenIGTLink v2 `TRANSFORM` streams carrying a measured 3D Left Coronary Ostium (LCA) position and 4-axis commands from an untrusted upstream AI visual-servoing planner (`cardiac/ai_tavr_planner.py`), models distal pose via constant-curvature continuum steerable-catheter kinematics (Webster & Jones, 2010), predicts +30 ms ostial motion using a **160-sample quasi-periodic cardiac cycle-template + slew-clamped α–β predictor** wrapped in a **Control Barrier Function (CBF) reachable-set margin**, solves inverse pull-wire servo angles, enforces a **coaxial balloon-deployment interlock** (`0.0 atm` off-axis), clamps `ESTOP` over QNX `MsgSend` on `NaN`/`Inf` telemetry, requires **3 consecutive verified safe frames** before re-arming `RUN`, and transmits **10 ms non-blocking QNX Kernel Pulses (`MsgSendPulse`)**.
2. **`qnx/src/surggate_supervisor.c` (`SCHED_FIFO` priority 63, `/dev/surggate/actuator` Resource Manager):** spawns the controller via `posix_spawn()`, services synchronous QNX `MsgSend` (`_IO_WRITE`) state transitions, and runs a **priority-63 QNX Kernel-Pulse Dead-Man Watchdog** (`ChannelCreate` + `MsgReceivePulse` + 5 ms `CLOCK_MONOTONIC` `SIGEV_PULSE` timer, 30 ms timeout) that clamps `ESTOP` both on `SIGKILL` crashes (`14.9 ms`) and on `SIGSTOP` deadlocks/hangs (`22.6 ms`, where POSIX `waitpid()` never wakes).

**Is not:** a certified medical device, a physical safety relay, a clinically validated biomechanical heart model, or a worst-case execution time (WCET) guarantee. The 8-layer cut-away heart, upstream neural fluoroscopy policy, 4-axis CRTK (`Collaborative Robotics Toolkit`) robotic catheter carriage (30 ms servo lag), and `/dev/surggate/actuator` hardware boundary are simulated, and ostial motion is a **McSharry ECGSYN-driven synthetic trajectory** (ECGSYN models the ECG waveform; the mapping to 3D LCA ostium displacement and Wiggers pressure is our synthetic test signal). In physical hardware, motor stages and fast-vent solenoids must be owned *exclusively* by the QNX gate so enforcement cannot be bypassed.

![Architecture and trust boundary](docs/visuals/01_architecture.svg)

---

## Results

All numbers below are produced by scripts in this repository and committed under `evidence/` and `benchmarks/results/`.

### Proof 1 — ostial exclusion & predictor evaluation on the same QNX 8.0 process

Same synthetic aortic-root trajectory (1,000 frames at 10 ms), same QNX 8.0 process, catheter commanded toward the Left Coronary Sinus (`pitch = −34.0°, yaw = +3.5°, insert = +0.5 mm`), toggling only two mode words. *True clearance* = distance from the effective catheter/valve control point to the true LCA ostium position **30 ms later** (matching the 30 ms servo time constant) minus the 4 mm ostial radius. Reproduce: `python evaluation/run_fixture_eval.py`.

| Scenario | Mode | Min true clearance | Frames inside ostium | Frames < 2 mm | Position error to future ostium, RMSE / max |
| :--- | :--- | ---: | ---: | ---: | ---: |
| 72 bpm | A: fixture OFF | −2.57 mm | 141 | 916 | 0.67 / 5.94 mm *(QP-CBF)* |
| 72 bpm | B: fixture ON, no prediction (static 6 mm) | −2.44 mm | 25 | 637 | 1.16 / 5.60 mm *(measured)* |
| 72 bpm | **C: fixture ON, QP + α–β + CBF (+30 ms)** | **+1.17 mm** | **0** | **5** | **0.67 / 5.94 mm** |
| tachycardia | A: fixture OFF | −1.51 mm | 160 | 961 | 0.50 / 3.86 mm |
| tachycardia | B: fixture ON, no prediction (static 6 mm) | −0.62 mm | 6 | 661 | 0.76 / 3.43 mm |
| tachycardia | **C: fixture ON, QP + α–β + CBF (+30 ms)** | −0.57 mm | **1** | **13** | **0.50 / 3.86 mm** |

Key findings:
- **Why quasi-periodic + CBF beats linear velocity prediction on beating hearts:** Linear constant-velocity α–β extrapolation overshoots sharp R-wave systolic reversals. Matching cardiac X/Z phase over a 160-sample circular cycle history (`55–165 bpm`) lowers 30 ms future-position RMSE by **42%** at 72 bpm (`1.157 → 0.671 mm`) and **34%** under irregular tachycardia (`0.759 → 0.500 mm`).
- **Actuation-delay intrusion elimination:** Expanding the 6.0 mm exclusion sphere with a CBF reachable-set residual margin (which tightens when beat phase-lock is confident and widens during arrhythmia or beat-1 acquisition) drives +30 ms ostial intrusions from **141 → 0 / 1,000 frames** at 72 bpm (`+1.17 mm` min true clearance) and **160 → 1 / 1,000 frames** under 165 bpm irregular tachyarrhythmia (a single beat-1 cold-start frame before motion history accumulates), while `< 2 mm` margin violations drop from **637 → 5** and **661 → 13**.
- **Measured + predicted union prevents jump exposure:** On an instantaneous ostium jump, prediction-only projection leaves the catheter **5.30 mm** from the measured ostium centre (`< 6.0 mm`), whereas dual-sphere enforcement maintains **10.53 mm** (`>= 6.00 mm`, `2.00 mm` clearance).

![Prediction and timing evidence](docs/media/03_prediction_and_timing.png)

### Proof 2 — standalone periodic wake-up benchmark under load

`benchmarks/run_linux_loaded.sh` and the QNX runs write one JSON per run to `benchmarks/results/`; the chart is generated directly from those 20 stored files. Metric: wake-up lateness vs an absolute 1 ms schedule; deadline = lateness > 2 ms; 5 runs × 500 samples, 8 CPU hogs.

| Configuration | Policy applied | p99 across runs (min / median / max) | Runs with >2 ms misses |
| :--- | :--- | :--- | :--- |
| QNX `SCHED_FIFO` 62, QEMU guest | yes | 2.8 / 6.8 / 35.2 ms | 5 / 5 |
| QNX default priority, QEMU guest | yes | seconds (hogs share its priority) | 5 / 5 |
| Linux `SCHED_OTHER`, WSL2 native | yes | 7.0 / 10.7 / 11.5 ms | 5 / 5 |
| Linux `SCHED_FIFO` | **no** (`EPERM`; not escalated) | not a valid result | — |

**Honest reading:** Within QNX 8.0, `SCHED_FIFO` 62 cleanly preempts 8 equal-priority guest CPU hogs that stall default-priority threads for seconds. Across hosts, QNX runs inside 2-vCPU QEMU on the same WSL2 host that runs Linux natively, so host WSL2 scheduling dominates multi-millisecond guest tail jitter. Likewise, **Linux computes this small per-frame control function faster in the current host setup** (`~1 µs` native vs `~19–48 µs` in QEMU, `benchmarks/latest_benchmark.json`). SurgGate-RT uses QNX for microkernel process isolation, priority-63 kernel-pulse dead-man supervision, POSIX resource managers, and kernel tracing—not arithmetic throughput.

### Proof 3 — dual fault containment: `SIGKILL` crash AND `SIGSTOP` deadlock/hang

Measured live on QNX `CLOCK_MONOTONIC` while streaming 100 Hz OpenIGTLink frames (`python evaluation/fault_recovery.py live 18944 18950` → `evidence/fault_recovery.json`, raw console in `evidence/fault_console_excerpt.txt`):

| Milestone (QNX `CLOCK_MONOTONIC` ms) | 3A · `SIGKILL` Crash (`waitpid`) | 3B · `SIGSTOP` Freeze (QNX Pulse Watchdog) |
| :--- | ---: | ---: |
| Fault injected (`KILL` / `FREEZE`) | `0.0 ms` | `0.0 ms` |
| Fault detected (`waitpid` vs `30 ms` pulse gap `30.009 ms`) | `10.0 ms` | **`19.7 ms`** (`waitpid` is blind to `SIGSTOP`!) |
| `/dev/surggate/actuator` clamped to **`ESTOP`** | **`14.9 ms`** | **`22.6 ms`** (clamped *before* hung process exits) |
| Respawn via `posix_spawn()` (after 50 ms settle) | `66.8 ms` | `78.8 ms` |
| New controller listening (`/dev/surggate/arm`) | `124.1 ms` | `120.4 ms` |
| First valid frame processed (`ESTOP` still held) | `145.1 ms` | `138.4 ms` |
| **`ACTUATOR_REARMED=RUN` (3 consecutive verified safe frames)** | **`187.6 ms`** | **`185.4 ms`** |

![Dual fault recovery and QNX kernel-pulse watchdog timelines](docs/media/04_fault_recovery.png)

### Live edge-case & unit test suites

- `python tests/test_edge_cases.py 18944` — **11/11 pass** on live QNX 8.0 (`10/10` on standalone Linux `:18945`): `NaN` guard + `ESTOP` clamp, `Inf` guard + `ESTOP` clamp, `dist == 0` `+Z` singularity (verifying post-fault frame 1 remains `ESTOP`), truncated TCP frame, invalid OpenIGTLink type + **3-frame verified `RUN` re-arm**, persistent 25-frame single-socket `TCP_NODELAY` stream, 72→165 bpm arrhythmia, instantaneous ostium jump (measured sphere binds), stale-gap (`> 0.5 s`) predictor reset, coaxial balloon interlock (`0.0 atm` off-axis vs `6.0 atm` coaxial), and **live `SIGSTOP` controller freeze detected by the QNX priority-63 kernel-pulse watchdog (`32.5 ms` `ESTOP` clamp + `posix_spawn` recovery)**.
- `python -m unittest discover -s tests -v` — **4/4 pass** (ECGSYN hemodynamics, OpenIGTLink v2 binary framing + CRTK actuator plant, live virtual fixture + balloon interlock, and untrusted AI TAVR planner Simplex modes).

---

## Run it

```bash
# build (QNX 8.0 via qcc when SDP 8.0 is present, plus Linux gcc builds — 0 warnings on both)
bash qnx/build.sh

# boot QNX Neutrino 8.0 in QEMU with ports forwarded (18944 controller, 18950 supervisor control)
bash qnx/scripts/qemu_run.sh

# inside the QNX guest: priority-63 actuator watchdog/supervisor + priority-62 TAVR gate
/tmp/surggate_supervisor /tmp/surggate_rt 18944 18950 &

# host: 3-column surgical cockpit (Untrusted AI Left Rail | 3D Cut-Away Heart | QNX 8.0 Right Rail)
python studio/server.py            # http://127.0.0.1:8790
```

![Live recording-sized 1600×900 surgical cockpit](docs/media/05_live_workstation.png)

```bash
python evaluation/run_fixture_eval.py            # Proof 1 -> evidence/fixture_eval.json
python evaluation/fault_recovery.py live         # Proof 3A + 3B -> evidence/fault_recovery.json
python tests/test_edge_cases.py 18944            # 11/11 live edge cases + SIGSTOP pulse watchdog on QNX 8.0
python -m unittest discover -s tests -v          # 4/4 unit tests
```

## Protocol note (disclosed packing)

Frames are 106-byte OpenIGTLink v2 `TRANSFORM` messages over persistent `TCP_NODELAY` sessions using a disclosed **application-specific packing**: AI-proposed pull-wire pitch/yaw (`deg`) and insertion (`mm`) in body floats `0..2`, controller mode words in floats `3..4` (`fixture_off`, `predict_on`), balloon pressure (`atm`) in float `5`, and measured 3D Left Coronary Ostium coordinates (`mm`) in translation floats `9..11`. The 3×3 block therefore does **not** hold a rigid-body rotation matrix.

## Where the QNX-specific parts are

- `qnx/src/surggate_rt.c` — `/dev/surggate/arm` Resource Manager (`dispatch_create`, `resmgr_attach`, `iofunc_*`), `SCHED_FIFO` 62 (`62f` in `pidin`), synchronous QNX `MsgSend` (`_IO_WRITE`) transitions to `/dev/surggate/actuator`, 10 ms `ConnectAttach` + `MsgSendPulse` heartbeats, `ClockCycles()` timing, `trace_logf()` kernel events, continuum catheter FK/IK, quasi-periodic + CBF ostial projection, coaxial balloon interlock, and 3-frame verified `RUN` re-arm.
- `qnx/src/surggate_supervisor.c` — `/dev/surggate/actuator` Resource Manager (`resmgr_msgread` `_IO_WRITE` + JSON `_IO_READ`) at `SCHED_FIFO` 63, `ChannelCreate` + `MsgReceivePulse` + 5 ms `CLOCK_MONOTONIC` `SIGEV_PULSE` (`timer_create`) 30 ms dead-man watchdog, `posix_spawn()` controller creation, and `CLOCK_MONOTONIC` + `trace_logf()` fault telemetry (`KILL` / `FREEZE` / `STATUS`).
- `qnx/src/rt_jitter_bench.c` — standalone periodic wake-up benchmark (`ClockPeriod`, `clock_nanosleep`).
- `evidence/surggate.kev` & `evidence/qnx_kernel_trace_excerpt.txt` — authentic QNX 8.0.0 (`procnto-smp-instr`) kernel trace captured via `/system/bin/tracelogger` and decoded via `traceprinter`, showing `/dev/surggate/arm`, `/dev/surggate/actuator`, `KER_CALL :MSG_SENDV/11`, `KER_CALL :MSG_SEND_PULSE/20`, `SURGGATE_WD_TRIP gap_ms=30.01`, and `KER_CALL :SIGNAL_KILL/26`, alongside `evidence/qnx_guest_inspect.txt`.

## License

MIT — see [LICENSE](LICENSE).
