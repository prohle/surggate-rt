> **Archived before the ModularCirc revision.** See [current submission and demo](../SUBMISSION.md) and [reproduction instructions](../README.md). Earlier measurements do not validate this revision.

# SurgGate-RT — Judging Strategy & Rubric Alignment

**Competition:** QNX Global Hackathon (<https://qnx.devpost.com/>, rules verified 2026-12-06 EST at <https://qnx.devpost.com/rules>)  
**Submission Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Selected Category:** **Robotics & Medical** (selects exactly one category on Devpost)  
**Targeted Bonus:** **Best Use of QNX-specific Technologies**

## Prize Target & Stacking Arithmetic

- **Grand Prize:** **$10,000 USD** + *Code the Future* Podcast episode + Coffee chat with QNX CEO John Wall (Category Winner fallback: **$4,000 USD**; Category Runner-Up: **$2,000 USD**; Honorable Mention: **$1,000 USD**). Overall and category awards do **not** stack with one another.
- **Bonus Prize (Best Use of QNX-specific Technologies):** **$3,500 USD** (Best Codelab/Tutorial is also $3,500 USD, but bonuses do **not** stack with each other).
- **Community Choice:** QNX blog/social feature + swag (no cash amount; stacks with Overall + Bonus).
- **Maximum Stackable Cash:** **$13,500 USD** (**$10,000 USD** Grand Prize + **$3,500 USD** Best Use of QNX-specific Technologies) + Community Choice.

---

## Core Positioning (Simplex Safety Gate + Total Measurement Honesty)

Judges in medical robotics and real-time operating systems penalize exaggerated safety claims ("hardware-enforced", "WCET-guaranteed", "clinically validated") within seconds, while rewarding genuine microkernel architectures that make embodied AI deployable. Our strategic wedge pairs the **Simplex Safety Architecture (Sha, *IEEE Software* 2001)** with **verifiable native QNX 8.0 microkernel execution**:

> *"SurgGate-RT demonstrates a native QNX 8.0 Simplex safety-gate pipeline for AI-assisted steerable transcatheter heart-valve surgery: an untrusted neural fluoroscopy policy proposes 4-axis catheter and balloon commands upstream, while two isolated QNX 8.0 real-time processes (`/dev/surggate/arm` at `SCHED_FIFO` 62 and `/dev/surggate/actuator` at `SCHED_FIFO` 63) enforce a quasi-periodic Control Barrier Function (CBF) coronary exclusion envelope, coaxial balloon interlock, and 30 ms kernel-pulse dead-man watchdog."*

Because official rules note that *"Judges are not required to test or run the project and may evaluate based solely on the text description, images, and video provided"*, every proof is rendered directly into self-contained figures (`01`–`06`) embedded in [`README.md`](../README.md) and backed by committed JSON/console/`.kev` trace artifacts under [`evidence/`](../evidence/) and [`benchmarks/results/`](../benchmarks/results/).

---

## Stage One — Baseline Fit (Pass / Fail)

| Gate | How SurgGate-RT Clears It |
| :--- | :--- |
| Targets QNX 8.0 (QNX Everywhere) on hardware or QEMU | Compiled natively with QNX SDP 8.0 (`qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra`, **0 warnings**) and executed inside a QNX Neutrino 8.0 (`procnto-smp-instr`) QEMU x86_64 guest (`qnx/scripts/qemu_run.sh`). |
| Genuine QNX usage, not naming QNX in README | Dual POSIX-path QNX Resource Managers (`/dev/surggate/arm` at `SCHED_FIFO` 62 and `/dev/surggate/actuator` at `SCHED_FIFO` 63), synchronous `MsgSend` (`_IO_WRITE` / `_IO_READ`), `ChannelCreate` / `ConnectAttach` / `MsgSendPulse` / `MsgReceivePulse`, `CLOCK_MONOTONIC` `SIGEV_PULSE` `timer_create` 30 ms dead-man watchdog, `posix_spawn()`, `ClockCycles()`, `ClockPeriod()`, and QNX `.kev` kernel tracing (`tracelogger` / `traceprinter`). |
| Open-source repo + `< 3:00` YouTube video | MIT-licensed repo with 1-command reproduction scripts, automated GitHub Actions CI, and a 2:50 demonstration cut (`docs/demo_script_2m50s.md`). |
| Entrant eligibility | Entrant age (18+), eligible residency, and absence of BlackBerry/QNX/Devpost conflicts remain `UNVERIFIED` until entrant signs off in [`SUBMISSION.md`](../SUBMISSION.md) by **2026-12-14 6:00 pm EST**. |

---

## Stage Two — Four Equally Weighted Criteria (25% Each)

### 1. Technological Implementation (25%)
- **Dual-process native QNX 8.0 C stack:** `surggate_rt.c` (`SCHED_FIFO` 62), `surggate_supervisor.c` (`SCHED_FIFO` 63), and `rt_jitter_bench.c` compile with **0 warnings** under both `qcc` and `gcc` from the same source tree.
- **Three causal proofs instead of assertions:**
  1. **Quasi-periodic CBF ostial exclusion & balloon interlock (`evidence/fixture_eval.json`):** Using constant-curvature continuum steerable-catheter kinematics (Webster & Jones, 2010) in the human aortic-root frame, Mode C cuts 30 ms future-position RMSE by **34–42%** vs zero-order hold (`1.157 → 0.671 mm` at 72 bpm; `0.759 → 0.500 mm` in tachycardia) and drives +30 ms LCA ostium intrusions from **`141 → 0 / 1,000`** at 72 bpm (`+1.17 mm` min true clearance) and **`160 → 1 / 1,000`** in 165 bpm irregular tachycardia, while inhibiting off-axis `6.0 atm` balloon deployment (`0.0 atm`).
  2. **Loaded periodic wake-up distribution (`benchmarks/results/*.json`):** 20 stored runs (5 runs × 500 samples × 8 CPU hogs) comparing QNX `SCHED_FIFO` 62 vs default priority in QEMU and Linux `SCHED_OTHER` on WSL2, disclosing candidly why host WSL2 scheduling dominates QEMU guest jitter and why native Linux computes the small arithmetic loop faster (`~1 µs` vs `~19–48 µs` in QEMU).
  3. **Dual fault containment — `SIGKILL` crash AND `SIGSTOP` deadlock (`evidence/fault_recovery.json`):** Measured on QNX `CLOCK_MONOTONIC` under 100 Hz streaming. On `SIGKILL`, `waitpid()` clamps `/dev/surggate/actuator` to `ESTOP` in **`14.9 ms`**. On `SIGSTOP` (a hung/deadlocked controller where POSIX `waitpid()` never wakes!), the priority-63 QNX kernel-pulse dead-man timer trips at **`30.009 ms`** gap (`19.7 ms` from injection), clamps `ESTOP` at **`22.6 ms`** *before* killing the hung process, respawns via `posix_spawn()`, and holds `ESTOP` until **3 consecutive verified safe frames** (`185.4 ms`).
- **11/11 live QNX edge-case suite + 4/4 unit tests (`tests/test_edge_cases.py`, `tests/test_surggate.py`):** `NaN` + `ESTOP`, `Inf` + `ESTOP`, `dist == 0` singularity, truncated TCP frame, invalid OpenIGTLink type + 3-frame `RUN` re-arm, persistent 25-frame `TCP_NODELAY` session, 72→165 bpm arrhythmia, instantaneous ostium jump, stale-gap reset, coaxial balloon interlock, and live `SIGSTOP` pulse-watchdog recovery.

### 2. Design (25%)
- **3-Column Unobstructed Surgical Cockpit (`studio/index.html` + `studio/heart.html`):** Built directly around our 8-layer peelable/cut-away 3D anatomical heart with **zero overlapping labels on the heart or catheter**—Left Rail (`Untrusted AI` + controls + layer peel + legend), massive full-height split/single 3D heart & TAVR hardware Center Stage (`14F` steerable sheath, `0.035"` LV apex J-guidewire, motorized handle carriage, dog-bone balloon, 72-strut CoCr tri-leaflet bioprosthesis, intact coronary arterial tree, and unoccluded 3D amber correction vector), and Right Rail (`QNX 8.0 CBF Gate` + `Simulated CRTK Drive` + 3 Proof KPIs + live QNX IPC console).
- **Six self-explanatory README figures (`01`–`06`):** Architecture & Simplex trust boundary (`01`), split Before/After coronary save (`02`), prediction & loaded timing (`03`), dual `SIGKILL` + `SIGSTOP` pulse-watchdog recovery (`04`), live `1600×900` cockpit (`05`), and coaxial `6.0 atm` 24 mm CoCr valve deployment (`06`).

### 3. Potential Impact (25%)
- **Concrete clinical & commercial wedge for QNX 8.0:** Structural-heart robotics (robotic TAVR/TMVR) wants vision/AI-assisted annular centering, yet fluoroscopy contrast washout, calcification glare, or software deadlocks cannot be allowed to occlude a coronary ostium (`40–50%` acute mortality).
- **Irrefutable microkernel argument (`Proof 3B`):** A single monolithic process or `waitpid()`-only wrapper fails silently when a controller thread hangs or freezes (`SIGSTOP` / deadlock). Separating the trajectory gate (`SCHED_FIFO` 62) from the priority-63 `/dev/surggate/actuator` kernel-pulse watchdog (`SCHED_FIFO` 63) proves why QNX Neutrino 8.0's message-passing microkernel is purpose-built for medical actuator gating.

### 4. Innovation & AI Creativity (25%)
- **Simplex medical AI gating (`cardiac/ai_tavr_planner.py` → `surggate_rt.c`):** A genuine 2-layer neural visual-servoing policy operating on 60 ms delayed fluoroscopy enters an injectable **contrast-washout hallucination mode** (`0.14` SNR, `89%` overconfident softmax attention on calcified LCC tissue), proposing `-34°` ostial collision and premature `6.0 atm` deployment—deterministically intercepted in real time by QNX 8.0.
- **Quasi-periodic cardiac cycle-template + Control Barrier Function (CBF) reachable tube:** Overcomes linear α–β systolic R-wave overshoot in `< 50 µs` of C while dynamically scaling the CBF exclusion radius with beat phase-lock confidence.

---

## Bonus Target — Best Use of QNX-Specific Technologies ($3,500 USD)

1. **Dual QNX POSIX Resource Managers (`resmgr_attach`, `dispatch_create`, `iofunc_*`, `resmgr_msgread`):** `/dev/surggate/arm` (`SCHED_FIFO` 62) and `/dev/surggate/actuator` (`SCHED_FIFO` 63) communicating over synchronous QNX `MsgSend` (`_IO_WRITE` / `_IO_READ`).
2. **Native QNX Kernel Pulses & Timer Pulses (`ChannelCreate`, `ConnectAttach`, `MsgSendPulse`, `MsgReceivePulse`, `SIGEV_PULSE` + `timer_create`):** 10 ms non-blocking heartbeats monitored by a 5 ms kernel timer pulse at priority 63 (`38,000+` verified pulses; catches `SIGSTOP` deadlocks in `30.009 ms`).
3. **`posix_spawn()` Real-Time Process Creation & Strict `SCHED_FIFO` Hierarchy (`63 > 62 > 10`):** Zero `fork()` inside multi-threaded real-time processes.
4. **Cycle-Accurate Timing (`ClockCycles()`, `SYSPAGE_ENTRY(qtime)->cycles_per_sec`) & `ClockPeriod()`.**
5. **Instrumented Microkernel `.kev` Tracing (`procnto-smp-instr`, `tracelogger`, `traceprinter`):** Committed `evidence/surggate.kev` + `evidence/qnx_kernel_trace_excerpt.txt` proving `MSG_SENDV`, `MSG_SEND_PULSE`, `SURGGATE_WD_TRIP`, and `SIGNAL_KILL`.
