> **Archived before the ModularCirc revision.** See [current submission and demo](../SUBMISSION.md) and [reproduction instructions](../README.md). Earlier measurements do not validate this revision.

# SurgGate-RT — Devpost Submission Copy

**Competition:** QNX Global Hackathon (<https://qnx.devpost.com/>)  
**Hard Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Category (Select One):** `Robotics & Medical`  
**Bonus Target:** `Best Use of QNX-specific Technologies` ($10,000 USD Grand Prize + $3,500 USD Bonus stackable up to **$13,500 USD** max cash + Community Choice)

---

## Project Title
**SurgGate-RT: QNX 8.0 Simplex Gate for AI Heart-Valve Surgery**

## Elevator Pitch (≤ 200 characters)
Native QNX 8.0 Simplex safety gate for AI-assisted transcatheter heart-valve surgery: quasi-periodic CBF coronary exclusion, balloon interlock & prio-63 kernel-pulse watchdog verified by .kev traces.

---

## Full Project Description (Paste into Devpost Story)

### Inspiration
Robotic-assisted structural-heart procedures such as Transcatheter Aortic Valve Replacement (TAVR) increasingly explore vision- and AI-guided catheter centering. Yet fluoroscopy contrast washout, radiopaque cusp calcification, or upstream software hangs create acute failure modes: deflecting a 14F delivery catheter or expanding a 6 atm deployment balloon over the Left Coronary Ostium (LCA) just millimeters above the aortic annulus carries a 40–50% acute mortality risk. Furthermore, if a trajectory controller deadlocks or freezes mid-beat, a naive `waitpid()` wrapper never wakes. Embodied surgical AI needs a **Simplex safety gate** built on an isolated, message-passing real-time microkernel.

### What it does
**SurgGate-RT** implements a reproducible, native **QNX Neutrino 8.0** two-process Simplex safety gate between an untrusted upstream AI visual-servoing TAVR policy and a simulated 4-axis CRTK (`Collaborative Robotics Toolkit`) robotic catheter carriage inside an 8-layer cut-away 3D beating human heart:

1. **Untrusted Upstream AI TAVR Policy (`cardiac/ai_tavr_planner.py`):** A 2-layer `tanh` neural visual-servoing controller operating on 60 ms delayed fluoroscopy landmarks. Under normal contrast (`0.94` SNR), it tracks the coaxial aortic annulus `(0, 0, 0) mm`. Under simulated **contrast-bolus washout (`0.14` SNR)**, radiopaque Left Coronary Cusp calcium hijacks attention (`0.91` weight, `89%` overconfident softmax score), steering `-34.0°` directly into the Left Coronary Ostium while proposing `6.0 atm` balloon deployment.
2. **QNX 8.0 Trajectory & Deployment Gate (`qnx/src/surggate_rt.c`, `SCHED_FIFO` 62, `/dev/surggate/arm`):** Consumes persistent 106-byte OpenIGTLink v2 `TRANSFORM` streams, models 3D catheter pose via constant-curvature continuum steerable-catheter kinematics (Webster & Jones, 2010), predicts +30 ms LCA ostium motion via a **160-sample quasi-periodic cardiac cycle-template + slew-clamped α–β predictor**, projects unsafe poses out of a **Control Barrier Function (CBF) reachable-set exclusion envelope** around **both** measured and +30 ms predicted ostium centres, solves 16-iteration inverse pull-wire servo angles, inhibits `6.0 atm` balloon inflation off-axis (`0.0 atm`), clamps `ESTOP` on `NaN`/`Inf` inputs, requires **3 consecutive verified safe frames** before re-arming `RUN`, and emits **10 ms QNX `MsgSendPulse` heartbeats**.
3. **QNX 8.0 Priority-63 Actuator Gate & Kernel-Pulse Dead-Man Watchdog (`qnx/src/surggate_supervisor.c`, `SCHED_FIFO` 63, `/dev/surggate/actuator`):** Spawns the controller via `posix_spawn()`, services synchronous QNX `MsgSend` (`_IO_WRITE`) state transitions, and runs a 5 ms `CLOCK_MONOTONIC` `SIGEV_PULSE` kernel timer monitoring 10 ms heartbeat pulses (30 ms dead-man window)—catching **both** `SIGKILL` crashes (`14.9 ms` `ESTOP`) and `SIGSTOP` freezes/deadlocks (`22.6 ms` `ESTOP`, where POSIX `waitpid()` is completely blind).
4. **3-Column Unobstructed 3D Heart & TAVR Surgical Cockpit (`studio/index.html`, `studio/heart.html`):** Built around our 8-layer peelable/cut-away 3D anatomical heart (trabeculated LV/RV, papillary muscles, chordae tendineae, 4 beating valves, intact coronary arterial tree, and 5,000 toggleable erythrocytes) with dedicated Left/Right telemetry rails so zero text overlaps the 3D heart or 72-strut cobalt-chromium bioprosthetic valve.

### What this is — and what it is not (Scope & Trust Boundary)
- **Simulated hardware & biological boundary:** The 3D heart, upstream neural fluoroscopy policy, 4-axis CRTK catheter plant (30 ms servo lag), and `/dev/surggate/actuator` safe-state boundary are simulated. Ostial motion is a **McSharry ECGSYN-driven synthetic trajectory** (ECGSYN models the ECG waveform; the 3D LCA ostium displacement and Wiggers pressure mapping is our synthetic test signal, not a clinically validated biomechanical heart model). No medical certification or hardware WCET guarantee is claimed.
- **Physical deployment requirement:** On physical surgical hardware, CAN/EtherCAT/SPI servo drives and fast-vent solenoids must be owned *exclusively* by the QNX gate so upstream AI/Linux nodes cannot bypass enforcement.
- **Disclosed protocol packing:** Frames use 106-byte OpenIGTLink v2 `TRANSFORM` messages with disclosed application-specific float packing (pull-wire pitch/yaw/insertion in floats `0..2`, mode words in `3..4`, balloon pressure in `5`, measured LCA ostium `[mm]` in `9..11`); the 3×3 block is not a rigid-body rotation matrix.

---

### Exact QNX 8.0 Files, Functions & Verifiable Evidence

- **Toolchain & Target Environment:**
  - **QNX Version:** QNX Neutrino RTOS **8.0.0** (`procnto-smp-instr`, `2026/10/30-09:10:05EDT x86pc x86_64`) in QEMU x86_64 (`qnx/scripts/qemu_run.sh`).
  - **Compiler:** QNX SDP 8.0 `qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra` (`qnx/build.sh`, `qnx/Makefile`, **0 warnings**).
- **QNX-Specific C Source & APIs:**
  - `qnx/src/surggate_rt.c`:
    - **POSIX Resource Manager (`/dev/surggate/arm`):** `dispatch_create()`, `iofunc_func_init()`, `iofunc_attr_init()`, `resmgr_attach()`, `dispatch_context_alloc()`, `dispatch_block()`, `dispatch_handler()`, `sg_io_read()`.
    - **QNX Native IPC & Pulses:** Synchronous `write()`/`MsgSend` (`_IO_WRITE`) to `/dev/surggate/actuator`, plus `ConnectAttach()` and `MsgSendPulse(..., PULSE_CODE_HEARTBEAT, my_pid)` at 10 ms period.
    - **Real-Time Scheduling, Cycle Timing & Kernel Trace:** `SCHED_FIFO` priority **62** (`62f` in `pidin`), `ClockCycles()` + `SYSPAGE_ENTRY(qtime)->cycles_per_sec`, `trace_logf(_NTO_TRACE_USERFIRST + 0..3, ...)`.
  - `qnx/src/surggate_supervisor.c`:
    - **Second POSIX Resource Manager (`/dev/surggate/actuator`):** `SCHED_FIFO` priority **63**, implementing both `act_io_read()` and `act_io_write()` (`resmgr_msgread`).
    - **Kernel-Pulse Dead-Man Watchdog:** `ChannelCreate()`, `ConnectAttach()`, `SIGEV_PULSE_INIT()`, `timer_create(CLOCK_MONOTONIC, ...)`, `timer_settime()` (5 ms tick), `MsgReceivePulse()` (30 ms dead-man clamp).
    - **Real-Time Process Creation:** `posix_spawn()` + `posix_spawn_file_actions_*` (eliminating `fork()` in a multi-threaded RT supervisor).
  - `qnx/src/rt_jitter_bench.c`: `ClockPeriod(CLOCK_REALTIME, ...)` and `clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, ...)` under 8 CPU hogs.
- **Committed QNX 8.0 Guest Outputs (`evidence/` & `benchmarks/results/`):**
  - `evidence/surggate.kev` & `evidence/qnx_kernel_trace_excerpt.txt`: Real QNX 8.0 `.kev` trace captured via `/system/bin/tracelogger -s 5 -f /tmp/surggate.kev` and decoded via `traceprinter`, showing `path:/dev/surggate/arm`, `path:/dev/surggate/actuator`, `KER_CALL :MSG_SENDV/11`, `KER_CALL :MSG_SEND_PULSE/20`, `SURGGATE_WD_TRIP gap_ms=30.01`, and `KER_CALL :SIGNAL_KILL/26`.
  - `evidence/qnx_guest_inspect.txt`: Live guest `uname -a`, `cat /dev/surggate/arm`, `cat /dev/surggate/actuator` (`38,453` pulses, `VERIFIED_3_FRAMES`), and `pidin` thread states.

---

### Three Reproducible Quantitative Proofs

1. **Proof 1 — Quasi-Periodic CBF Ostial Exclusion (`evaluation/run_fixture_eval.py` → `evidence/fixture_eval.json`):** Across 1,000 frames evaluated against the true LCA ostium position **30 ms later**, Mode C cuts future-position RMSE by **42%** at 72 bpm (`1.157 → 0.671 mm`) and **34%** in tachycardia (`0.759 → 0.500 mm`), driving +30 ms ostial intrusions from **141 → 0 / 1,000** at 72 bpm (`+1.17 mm` min true clearance) and **160 → 1 / 1,000** under 165 bpm irregular tachycardia (1 beat-1 cold-start frame), while cutting `< 2 mm` margin violations from **637 → 5** and **661 → 13**.
2. **Proof 2 — Loaded 1 kHz Periodic Wake-Up Benchmark (`benchmarks/results/*.json`, 20 runs):** Within QNX 8.0, `SCHED_FIFO` 62 achieves **6.8 ms** median p99 wake-up lateness under 8 CPU hogs whereas default priority stalls for seconds. Disclosed candidly: native Linux on the host computes the small per-frame arithmetic faster (`~1 µs` vs `~19–48 µs` in QEMU), and host WSL2 scheduling dominates multi-millisecond QEMU tail jitter.
3. **Proof 3 — Dual `SIGKILL` Crash & `SIGSTOP` Deadlock Watchdog (`evaluation/fault_recovery.py` → `evidence/fault_recovery.json`):** Measured on QNX `CLOCK_MONOTONIC` under 100 Hz streaming:
   - **3A (`SIGKILL` crash):** `10.0 ms` exit detected → **`14.9 ms` `ESTOP` clamp** → `66.8 ms` `posix_spawn` → `145.1 ms` first valid frame → **`187.6 ms` 3-frame verified `RUN` re-arm**.
   - **3B (`SIGSTOP` hang, where `waitpid()` never wakes):** **`19.7 ms` QNX pulse-watchdog trip (`30.009 ms` pulse gap)** → **`22.6 ms` `ESTOP` clamp** (before hung process exit) → `78.8 ms` `posix_spawn` → `138.4 ms` first valid frame → **`185.4 ms` 3-frame verified `RUN` re-arm**.
4. **Automated Verification:** **11/11** live QNX 8.0 edge cases (`tests/test_edge_cases.py 18944`) + **4/4** unit tests (`tests/test_surggate.py`) + GitHub Actions CI.

---

## Built With (Devpost Tags)
`qnx`, `qnx-8`, `c`, `posix`, `qemu`, `python`, `three.js`, `openigtlink`, `ai`, `robotics`, `medical-devices`
