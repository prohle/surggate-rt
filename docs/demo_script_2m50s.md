> **Archived before the ModularCirc revision.** See [current submission and demo](../SUBMISSION.md) and [reproduction instructions](../README.md). Earlier measurements do not validate this revision.

# SurgGate-RT — 2:50 Demonstration Video Script

**Target Duration:** **2:50** (strictly under the **3:00** official rule limit)  
**Submission Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Recording Spec:** `1600×900` (16:9), 60 fps, OBS / browser capture, clean microphone voiceover, **no background music**, **no third-party trademarks**.

---

## Pre-Flight Setup (Before Hitting Record)

1. Boot QNX Neutrino 8.0 (`procnto-smp-instr`) in QEMU: `bash qnx/scripts/qemu_run.sh`
2. Inside the QNX guest: `/tmp/surggate_supervisor /tmp/surggate_rt 18944 18950 &`
3. Start the host workstation server: `python studio/server.py`
4. Open `http://127.0.0.1:8790` in Chrome at `1600×900` (`100%` zoom, full-screen `F11`), with **AI Contrast-Dropout Drift** and **Inject Tachycardia** initially **OFF**.
5. Open four browser tabs ready to switch cleanly with `Ctrl+1..4`:
   - Tab 1: `docs/visuals/01_architecture.svg`
   - Tab 2: `http://127.0.0.1:8790` (Live 3-Column Surgical Cockpit)
   - Tab 3: `http://127.0.0.1:8790/visuals/prediction_and_timing.html`
   - Tab 4: `http://127.0.0.1:8790/visuals/fault_recovery.html`
6. Have one WSL terminal ready on `Alt+Tab` showing `cat evidence/qnx_guest_inspect.txt` and `tail -n 45 evidence/qnx_kernel_trace_excerpt.txt`.

---

## Shot-by-Shot Timeline & Voiceover

### 0:00–0:20 — Simplex AI Problem, Trust Boundary & Honest Scope (20 s)
- **On Screen:** Tab 1 (`docs/visuals/01_architecture.svg`). Cursor traces from `Untrusted AI TAVR Centering Policy` → `OpenIGTLink v2` → `QNX 8.0 Trajectory Gate (/dev/surggate/arm, SCHED_FIFO 62)` ↔ `QNX 8.0 Actuator Gate & Pulse Watchdog (/dev/surggate/actuator, SCHED_FIFO 63)` → `Simulated CRTK Catheter Drive`.
- **Voiceover:**
  > "AI visual-servoing can center a transcatheter heart valve automatically, but when fluoroscopy contrast washes out, calcified cusps can trick an AI planner into steering into the Left Coronary Ostium—or a software hang can freeze the actuator mid-beat. SurgGate-RT is a native QNX 8.0 Simplex safety gate between an untrusted neural TAVR planner and a simulated 4-axis CRTK robotic catheter carriage. In physical hardware, motor drives and balloon solenoids are owned exclusively by QNX."

### 0:20–1:10 — Genuine QNX 8.0 Execution & Proof 1: AI Hallucination Save + Coaxial Valve Deployment (50 s)
- **On Screen:**
  - `0:20–0:32`: Show terminal with `evidence/qnx_guest_inspect.txt` (`QNX noname 8.0.0`, `cat /dev/surggate/arm` at `62f`, `cat /dev/surggate/actuator` at `63f` with `38,453` kernel pulses).
  - `0:32–0:54`: Switch to Tab 2 (`http://127.0.0.1:8790`). Click **AI Contrast-Dropout Drift** (`SNR 0.14, AI Conf 89%`), **Deploy Heart Valve (6 atm)**, and **Inject Tachycardia**. Left viewport shows the untrusted AI plunging the 14F steerable sheath into the Left Coronary Ostium with an unguarded 6 atm balloon; right viewport shows QNX deflecting the catheter along the 3D amber vector (`+3.0 mm` clearance) and venting balloon pressure to `0.0 atm`.
  - `0:54–1:10`: Click **AI Contrast-Dropout Drift** OFF to restore coaxial annular tracking (`0°, 6.0 mm`)—watch QNX release the interlock and expand the 24 mm 72-strut cobalt-chromium tri-leaflet bioprosthesis inside the native 3-cusp aortic valve!
- **Voiceover:**
  > "Running natively on QNX 8.0 with dual POSIX resource managers at `/dev/surggate/arm` and `/dev/surggate/actuator`, both halves of our cut-away 3D heart query the same QNX controller on every frame. When contrast drops to 0.14 SNR, the overconfident AI steers minus 34 degrees into the Left Coronary Ostium and commands 6-atmosphere deployment. On the left, the ostium is occluded; on the right, QNX's continuum pull-wire inverse kinematics deflects the catheter outside the Control Barrier Function envelope and locks balloon pressure at zero. Restoring contrast returns coaxially to the annulus and expands the 24-millimeter cobalt-chromium valve."

### 1:10–1:40 — Quasi-Periodic + CBF Predictor Proof (30 s)
- **On Screen:** Switch to Tab 3 (`/visuals/prediction_and_timing.html`), highlighting the left trajectory chart and Proof 1 table.
- **Voiceover:**
  > "Why not a simple linear velocity predictor? Linear alpha-beta overshoots sharp R-wave systolic reversals. Matching cardiac phase over a 160-sample cycle template inside C cuts 30-millisecond future-position RMSE by up to 42 percent versus zero-order hold, and pairing it with a Control Barrier Function reachable-set margin drives ostial intrusions from 141 down to zero across 1,000 frames at 72 bpm, and from 160 down to a single cold-start frame under 165-bpm irregular tachycardia."

### 1:40–2:18 — Proof 3: `SIGKILL` Crash AND `SIGSTOP` Deadlock Kernel-Pulse Watchdog (38 s)
- **On Screen:**
  - `1:40–1:58`: Switch to Tab 2 (`http://127.0.0.1:8790`). Click **Crash (SIGKILL)**, then click **Freeze (SIGSTOP)**—watch the priority-63 QNX pulse watchdog catch the frozen controller, clamp `ESTOP`, respawn via `posix_spawn`, and re-arm `RUN` after 3 verified safe frames.
  - `1:58–2:18`: Switch to Tab 4 (`/visuals/fault_recovery.html`) showing Panels 3A (`14.8 ms` ESTOP) and 3B (`22.6 ms` pulse-watchdog ESTOP), then flash `evidence/qnx_kernel_trace_excerpt.txt` showing `MSG_SEND_PULSE` and `SURGGATE_WD_TRIP gap_ms=30.01`.
- **Voiceover:**
  > "Here is why QNX's microkernel matters. On a `SIGKILL` crash, `waitpid` clamps `/dev/surggate/actuator` to ESTOP in 14.8 milliseconds. But if a controller freezes or deadlocks—simulated with `SIGSTOP`—POSIX `waitpid` never wakes! Because our priority-63 QNX actuator gate monitors 10-millisecond `MsgSendPulse` heartbeats with a 5-millisecond `SIGEV_PULSE` kernel timer, it trips at 30.01 milliseconds, clamps ESTOP in 22.6 milliseconds before killing the hung process, respawns via `posix_spawn`, and holds ESTOP until three consecutive safe frames are verified—all captured in our `.kev` kernel trace."

### 2:18–2:50 — Proof 2: Honest Scheduling Distribution, Limitations & Repo (32 s)
- **On Screen:**
  - `2:18–2:35`: Show right panel of Tab 3 (`/visuals/prediction_and_timing.html` — 20 stored 1 kHz loaded wake-up runs).
  - `2:35–2:50`: Show `README.md` top summary + QNX file map + GitHub URL (`https://github.com/prohle/surggate-rt`).
- **Voiceover:**
  > "Finally, we report benchmarks honestly. Native Linux on the host computes this small arithmetic loop faster than emulated QNX in QEMU—one microsecond versus nineteen microseconds. Within QNX, `SCHED_FIFO` 62 preempts eight CPU hogs that stall default priority for seconds, while host WSL2 scheduling still dominates multi-millisecond QEMU tail jitter; bare-metal parity belongs on identical hardware like Raspberry Pi 5. Every C source, 11-test live edge suite, JSON proof, and `.kev` trace is reproducible in our MIT repository."
