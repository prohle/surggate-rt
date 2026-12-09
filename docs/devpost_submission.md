# SurgGate-RT — Devpost Submission Copy

**Competition:** QNX Global Hackathon (<https://qnx.devpost.com/>)  
**Hard Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Category (Select One):** `Robotics & Medical`  
**Bonus Target:** `Best Use of QNX-specific Technologies` ($10,000 USD Grand Prize + $3,500 USD Bonus stackable up to **$13,500 USD** max cash)

---

## Project Title
**SurgGate-RT: QNX 8.0 Motion-Filtering Exclusion Gate for Robotic Surgery**

## Elevator Pitch (≤ 200 characters)
A native QNX 8.0 motion-filtering controller & supervisor for a simulated surgical instrument: predicts synthetic coronary motion, enforces a moving no-cut zone, and measures fault & load behavior.

---

## Full Project Description (Paste into Devpost Story)

### Inspiration
In beating-heart surgical robotics, coronary vessels displace several millimeters every cardiac cycle while teleoperated or AI-originated instrument commands experience sensing, network, and actuation latency. If an upstream planner misbehaves, stalls on malformed telemetry, or crashes mid-motion, the actuator boundary needs an isolated, deterministic real-time gate that filters unsafe trajectories and holds a defined safe state during faults.

### What it does
**SurgGate-RT** demonstrates a reproducible, native **QNX Neutrino 8.0** motion-filtering pipeline for a simulated 3-DOF surgical instrument operating near a moving coronary vessel:
1. **Dual-Sphere Moving Exclusion Zone (`qnx/src/surggate_rt.c`):** Consumes 106-byte OpenIGTLink v2 `TRANSFORM` frames carrying a McSharry ECGSYN-driven synthetic coronary trajectory and commanded joint angles. It tracks vessel velocity with a variable-`dt` constant-gain α–β tracker (+30 ms lookahead) and projects any offending tooltip command outside a **6.0 mm exclusion envelope** (**4.0 mm** vessel radius + **2.0 mm** safety margin) enforced around **both** the current measured centre and the +30 ms predicted centre.
2. **Process Supervision & Simulated Safe-State Clamp (`qnx/src/surggate_supervisor.c`):** Monitors the QNX controller via `waitpid()`, immediately clamps a simulated actuator state (`/tmp/actuator_state` → `ESTOP`) when exit is detected, enforces a deliberate 50 ms settle delay, respawns the process, and records every transition on QNX `CLOCK_MONOTONIC` and in the QNX kernel trace stream.
3. **Recording-Legible Live Split-Screen Workstation (`studio/index.html`, `studio/fixture_scene.html`):** Queries the **same QNX 8.0 controller process** twice per tick (toggling only the fixture mode word at `dt == 0`) to visualize Fixture OFF vs. Fixture ON side-by-side with three live fault/stress actions (**Command Collision**, **Inject Tachycardia**, **Kill Controller**).

### What this is — and what it is not (Scope & Trust Boundary)
- **Simulated hardware boundary:** Instrument kinematics and `/tmp/actuator_state` are simulated, and the coronary displacement is a **McSharry ECGSYN-driven synthetic motion trajectory** (ECGSYN models the ECG waveform; the 3D displacement mapping is our synthetic test signal, not a validated biomechanical heart model).
- **Physical deployment requirement:** In physical hardware, actuator interfaces (CAN/EtherCAT/SPI motor stages) must be reachable *exclusively* through the QNX gate process; otherwise, enforcement could be bypassed.
- **Disclosed protocol packing:** Frames use 106-byte OpenIGTLink v2 `TRANSFORM` messages with an application-specific packing (joint commands in body floats `0..2`, mode words in floats `3..4`, measured vessel coordinates in translation floats `9..11`); the 3×3 block is therefore not a rigid-body rotation matrix.

---

### Exact QNX 8.0 Files, Functions & Verifiable Evidence

Per the hackathon verification rules, every QNX-specific component and output artifact is directly inspectable in the repository:

- **Toolchain & Target Environment:**
  - **QNX Version:** QNX Neutrino RTOS **8.0.0** (`procnto-smp-instr`, `2026/10/30-09:10:05EDT x86pc x86_64`) running in QEMU x86_64 (`qnx/scripts/qemu_run.sh`).
  - **Compiler:** QNX SDP 8.0 `qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra` (`qnx/build.sh`, `qnx/Makefile`, 0 warnings).
- **QNX-Specific C Source & APIs:**
  - `qnx/src/surggate_rt.c`:
    - **POSIX Resource Manager (`/dev/surggate/arm`):** `dispatch_create()`, `iofunc_func_init()`, `iofunc_attr_init()`, `resmgr_attach()`, `dispatch_context_alloc()`, `dispatch_block()`, `dispatch_handler()`, and `sg_io_read()` (`iofunc_read_verify`, `SETIOV`, `_IO_SET_READ_NBYTES`).
    - **Fixed-Priority Real-Time Scheduling:** `pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp)` at priority **62** (`62f` verified in `evidence/qnx_guest_inspect.txt`).
    - **Cycle-Counter Timing:** `ClockCycles()` scaled by `SYSPAGE_ENTRY(qtime)->cycles_per_sec`.
    - **Kernel Trace Instrumentation:** `trace_logf(_NTO_TRACE_USERFIRST, ...)` (`<sys/trace.h>`).
  - `qnx/src/surggate_supervisor.c`:
    - Process isolation, pipe-captured stdout ring buffer, `waitpid()` fault detection, `CLOCK_MONOTONIC` event timeline, and `trace_logf(_NTO_TRACE_USERFIRST + 2, ...)` fault markers.
  - `qnx/src/rt_jitter_bench.c`:
    - `ClockPeriod(CLOCK_REALTIME, ...)`, `SCHED_FIFO` priority 63 vs default priority, and absolute `clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, ...)` under 8 concurrent CPU-hog threads.
- **Committed QNX 8.0 Guest Outputs (`evidence/` & `benchmarks/results/`):**
  - `evidence/surggate.kev` & `evidence/qnx_kernel_trace_excerpt.txt`: Real QNX 8.0.0 `.kev` trace captured via `/system/bin/tracelogger -s 4 -f /tmp/surggate.kev` and decoded via `traceprinter`, showing `name:/proc/boot/procnto-smp-instr`, `path:/dev/surggate/arm`, `KER_CALL :SIGNAL_KILL/26`, and `USREVENT` deflection/recovery records.
  - `evidence/qnx_guest_inspect.txt`: Live guest `uname -a`, `cat /dev/surggate/arm`, and `pidin` thread states (`62f REPLY`, `10f RECEIVE`).

---

### Three Reproducible Quantitative Proofs

#### Proof 1 — Geometric Exclusion on the Same QNX 8.0 Process (`evaluation/run_fixture_eval.py` → `evidence/fixture_eval.json`)
1,000 frames (10 ms step) evaluated against the true vessel position **30 ms later** (assumed actuation delay):
- **72 bpm:** Vessel intrusion frames drop from **609** (Fixture OFF, min clearance `−3.50 mm`) to **35** (Fixture ON). Enforcing both measured and +30 ms α–β predicted spheres cuts `< 2 mm` margin violations from **534 → 409**.
- **Tachycardia (~165 bpm):** Vessel intrusion frames drop from **614** (`−3.30 mm`) to **12** (`−0.88 mm`), and `< 2 mm` margin violations drop from **537 → 471**.
- **Honest engineering finding:** With fixed gains (`α=0.45, β=0.25`), R-wave velocity overshoot gives larger 30 ms position RMSE than zero-order hold (`1.93 mm` vs `1.21 mm` at 72 bpm), and residual actuation-delay intrusions are reduced rather than eliminated. Conversely, enforcing the union of **both** measured and predicted spheres prevents predictor lag from exposing the vessel during an instantaneous jump (`6.00 mm` distance maintained vs `4.22 mm` under prediction-only).

#### Proof 2 — Loaded 1 kHz Periodic Wake-Up Benchmark (`benchmarks/results/*.json`)
20 stored runs (5 runs × 500 samples × 8 CPU hogs):
- On the QNX 8.0 QEMU guest, `SCHED_FIFO` priority 62 achieves **6.8 ms** median p99 wake-up lateness (`2.8–35.2 ms` range across 5 runs) whereas QNX default priority stalls for seconds behind equal-priority hogs.
- **Honest benchmark framing:** Native Linux on the WSL2 host computes the small per-frame arithmetic faster (`~1 µs` p50 vs `~19 µs` p50 in emulated QEMU, `benchmarks/latest_benchmark.json`), and host WSL2 scheduling dominates QEMU guest wake-up tail latency (`Linux SCHED_OTHER` native on WSL2 showed `10.7 ms` median p99; unprivileged `Linux SCHED_FIFO` recorded `sched_applied=false`). This is a scheduler-configuration observation under QEMU/WSL2, not an apples-to-apples bare-metal WCET comparison.

#### Proof 3 — Controller Crash Detection & Recovery (`evaluation/fault_recovery.py` → `evidence/fault_recovery.json`)
Measured on QNX `CLOCK_MONOTONIC` under 100 Hz streaming (`evidence/fault_console_excerpt.txt`):
- `0.0 ms`: `SIGKILL` injected into `surggate_rt`
- `3.6 ms`: Supervisor detects child exit via `waitpid()`
- `5.4 ms`: Simulated actuator state set to `ESTOP`
- `56.4 ms`: Respawn initiated after deliberate 50 ms settle
- `87.5 ms`: New QNX controller process listening (`/dev/surggate/arm` re-attached)
- `99.1 ms`: First valid frame processed; simulated actuator returns to `RUN` (`81.9 ms` client-observed outage)

#### Live Edge-Case Suite (`tests/test_edge_cases.py`)
**8/8 pass** against the live QNX 8.0 controller: `NaN` guard, `Inf` guard, `dist == 0` deterministic `+Z` retraction singularity, truncated TCP frame (`200 ms` `SO_RCVTIMEO` survival), invalid OpenIGTLink message type, 72→165 bpm arrhythmia transition, instantaneous vessel jump (measured sphere binds), and stale-timestamp (`> 0.5 s`) tracker reset.

---

### Challenges we ran into
- Avoiding common safety-demo overclaims: we replaced fixed-claim marketing labels with stored multi-run distributions, explicitly measured true clearance against future (+30 ms) vessel positions, and separated deterministic OS restart-to-serving latency (`~88 ms`) from client-cadence-dependent first-frame latency.
- Preventing predictor overshoot from degrading safety: testing instantaneous vessel jumps revealed that projecting out of a lookahead sphere alone can leave the tooltip inside the current measured exclusion sphere (`4.22 mm < 6.00 mm`), motivating our alternating dual-sphere projection.

### What's next for SurgGate-RT
1. Deploy the identical QNX 8.0 binaries onto bare-metal **Raspberry Pi 5** (`aarch64le`) alongside `PREEMPT_RT` Linux on identical hardware for a true hardware-level periodic jitter comparison and GPIO hardware E-STOP pin actuation.
2. Upgrade the fixed-gain α–β tracker to an adaptive covariance-tracking Kalman / cardiac-phase-locked filter tuned on clinical biplane fluoroscopy trajectories.
3. Separate joint commands and tissue measurements into standards-conformant multi-message OpenIGTLink `TRANSFORM` + `JOINT_STATE` streams.

---

## Built With (Devpost Tags)
`qnx`, `qnx-8`, `c`, `posix`, `qemu`, `python`, `three.js`, `openigtlink`, `robotics`, `medical-devices`
