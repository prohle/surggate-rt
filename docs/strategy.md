# SurgGate-RT — Judging Strategy & Rubric Alignment

**Competition:** QNX Global Hackathon (<https://qnx.devpost.com/>, rules verified 2026-12-06 EST at <https://qnx.devpost.com/rules>)  
**Submission Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Selected Category:** **Robotics & Medical** (selects exactly one category on Devpost)  
**Targeted Bonus:** **Best Use of QNX-specific Technologies**

## Prize Target & Stacking Arithmetic

- **Grand Prize:** **$10,000 USD** (Category Winner fallback: **$4,000 USD**; Category Runner-Up: **$2,000 USD**; Honorable Mention: **$1,000 USD**). Overall and category awards do **not** stack with one another.
- **Bonus Prize (Best Use of QNX-specific Technologies):** **$3,500 USD** (Best Codelab/Tutorial is also $3,500 USD, but bonuses do **not** stack with each other).
- **Community Choice:** QNX blog/social feature + swag (no cash amount; stacks with Overall + Bonus).
- **Maximum Stackable Cash:** **$13,500 USD** (**$10,000 USD** Grand Prize + **$3,500 USD** Best Use of QNX-specific Technologies).

---

## Core Positioning (Credibility-First Strategy)

Judges in medical robotics and real-time operating systems penalize exaggerated safety claims ("hardware-enforced", "zero-trust", "WCET-guaranteed", "clinically validated") within seconds. Our strategic wedge is **total measurement honesty paired with verifiable native QNX 8.0 execution**:

> *"SurgGate-RT demonstrates a native QNX 8.0 motion-filtering pipeline for a simulated surgical instrument: it predicts ECG-driven vessel motion, corrects tooltip commands that enter a moving no-cut zone, and evaluates scheduling and process-recovery behavior under fault and load conditions."*

Because official rules note that *"Judges are not required to test or run the project and may evaluate based solely on the text description, images, and video provided"*, every proof is rendered directly into self-contained figures embedded in [`README.md`](../README.md) and backed by committed JSON/console/trace artifacts under [`evidence/`](../evidence/) and [`benchmarks/results/`](../benchmarks/results/).

---

## Stage One — Baseline Fit (Pass / Fail)

| Gate | How SurgGate-RT Clears It |
| :--- | :--- |
| Targets QNX 8.0 (QNX Everywhere) on hardware or QEMU | Compiled natively with QNX SDP 8.0 (`qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra`) and executed inside a QNX Neutrino 8.0 (`procnto-smp-instr`) QEMU x86_64 guest (`qnx/scripts/qemu_run.sh`). |
| Genuine QNX usage, not naming QNX in README | Implements a POSIX-path QNX Resource Manager (`/dev/surggate/arm`), `SCHED_FIFO` priority 62, `ClockCycles()` cycle-counter instrumentation, `ClockPeriod()`, `waitpid()` process supervision, and QNX kernel event tracing (`tracelogger` / `traceprinter`). |
| Open-source repo + `< 3:00` YouTube video | MIT-licensed repo with 1-command reproduction scripts and a 2:50 demonstration cut (`docs/demo_script_2m50s.md`). |
| Entrant eligibility | Entrant age (18+), eligible residency, and absence of BlackBerry/QNX/Devpost conflicts remain `UNVERIFIED` until entrant signs off in [`SUBMISSION.md`](../SUBMISSION.md) by **2026-12-14 6:00 pm EST**. |

---

## Stage Two — Four Equally Weighted Criteria (25% Each)

### 1. Technological Implementation (25%)
- **Native QNX 8.0 C stack:** `surggate_rt.c`, `surggate_supervisor.c`, and `rt_jitter_bench.c` compile cleanly under `qcc` and `gcc` from the same source tree so host CI verifies functional parity while QNX runs provide target evidence.
- **Three causal proofs instead of assertions:**
  1. **Geometric exclusion & balloon interlock on the same QNX process (`evidence/fixture_eval.json`):** Using constant-curvature steerable transcatheter kinematics (Webster & Jones, 2010) in the human aortic-root frame, toggling only two mode words across 1,000 frames cuts Left Coronary Ostium (LCA) intrusions from `141` → `25` frames (72 bpm) and `160` → `6` frames (tachycardia), while enforcing both measured and +30 ms predicted spheres reduces `< 2 mm` margin violations from `637` → `345` (72 bpm) and `661` → `451` (tachycardia), prevents the ostium-jump edge case (`6.00 mm` vs `4.32 mm`), and inhibits off-axis `6.0 atm` balloon deployment (`0.0 atm`).
  2. **Loaded periodic wake-up distribution (`benchmarks/results/*.json`):** 20 stored runs (5 runs × 500 samples × 8 CPU hogs) comparing QNX `SCHED_FIFO` 62 vs default priority in QEMU and Linux `SCHED_OTHER` on WSL2, stating candidly why host WSL2 scheduling dominates QEMU guest jitter and why native Linux computes the small arithmetic loop faster (`~1 µs` vs `~19–27 µs` in QEMU).
  3. **Fault detection & simulated CRTK safe-state timeline (`evidence/fault_recovery.json`):** Measured on QNX `CLOCK_MONOTONIC` under 100 Hz streaming (`0.0 ms` SIGKILL → `3.6 ms` exit detected → `5.4 ms` simulated `ESTOP` locking CRTK servo brakes & fast-venting balloon → `56.4 ms` respawn → `87.5 ms` listening → `99.1 ms` first valid frame).
- **9/9 live edge-case hardening (`tests/test_edge_cases.py`):** `NaN`, `Inf`, `dist == 0` singularity, truncated TCP frame with 200 ms `SO_RCVTIMEO`, invalid OpenIGTLink type, sudden 72→165 bpm tachycardia, instantaneous ostium jump, stale-timestamp tracker reset, and coaxial balloon deployment interlock.

### 2. Design (25%)
- **Video-legible 1600×900 workstation (`studio/index.html`):** Stripped of clutter to 3 causal actions (**Command Collision**, **Inject Tachycardia**, **Kill Controller**), 3 live KPIs (**Min True Clearance**, **Scheduling Jitter**, **Recovery Time**), a split-screen 3D viewport (`studio/fixture_scene.html`) comparing Fixture OFF vs ON simultaneously from the same QNX 8.0 process, and a live QNX supervisor console strip.
- **Five self-explanatory README figures (`01`–`05`):** A judge skimming only text and images sees the trust boundary (`01_architecture.svg`), the split geometric correction (`02_fixture_before_after.png`), the prediction & jitter distributions (`03_prediction_and_timing.png`), the SIGKILL monotonic timeline (`04_fault_recovery.png`), and the live workstation (`05_live_workstation.png`).

### 3. Potential Impact (25%)
- **Concrete clinical-engineering problem:** In beating-heart cardiac interventions, coronary vessels displace several millimeters per beat while teleoperated or AI-assisted tool commands arrive with sensing and actuation lag. An independent motion-filtering gate between untrusted planning/teleop software and actuator drivers bounds geometric excursion and holds a safe state if the controller crashes.
- **Credible reason for QNX 8.0:** Surgical control requires process isolation (a crashed planner or controller cannot corrupt supervisor/driver memory), strict fixed-priority preemption (`SCHED_FIFO` 62 over background compute hogs), POSIX resource-manager namespaces (`/dev/surggate/arm`), and kernel-level execution tracing (`procnto-smp-instr` / `tracelogger`).

### 4. Innovation & AI Creativity (25%)
- **Dual-sphere union virtual fixture (measured ∪ +30 ms predicted):** Pure lookahead predictors overshoot on sharp systolic R-wave peaks or lag sudden tissue jumps, exposing the real vessel. Enforcing the union of the current measured exclusion sphere and the +30 ms α–β predicted sphere protects against both actuation lag and predictor overshoot, proven quantitatively in Proof 1 and Edge Case 7.
- **Same-process A/B counterfactual:** By supporting a per-frame `dt == 0` tracker-reuse query with `fixture_off`, the QNX controller itself computes both the raw unguarded outcome and the enforced outcome on the identical state trajectory in real time.

---

## Bonus Target — Best Use of QNX-Specific Technologies ($3,500 USD)

1. **QNX Resource Manager (`resmgr_attach`, `dispatch_create`, `iofunc_*`):** Exposes live controller state at `/dev/surggate/arm` (`qnx/src/surggate_rt.c`).
2. **Cycle-Accurate QNX Instrumentation (`ClockCycles()`, `SYSPAGE_ENTRY(qtime)->cycles_per_sec`):** Measures per-frame internal decision latency inside QNX (`qnx/src/surggate_rt.c`).
3. **Real-Time Scheduling & Timer Primitives (`SCHED_FIFO` priority 62, `ClockPeriod()`, `clock_nanosleep(TIMER_ABSTIME)`):** Evaluated under 8 concurrent CPU hogs (`qnx/src/rt_jitter_bench.c`).
4. **Instrumented Microkernel Tracing (`procnto-smp-instr`, `tracelogger`, `traceprinter`):** Captures real `.kev` kernel event traces from the running QNX 8.0 guest during frame processing and fault recovery (`evidence/`).
