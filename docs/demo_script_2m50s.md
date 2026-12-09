# SurgGate-RT — 2:50 Demonstration Video Script

**Target Duration:** **2:50** (strictly under the **3:00** official rule limit)  
**Submission Deadline:** **2026-12-15 2:00 pm EST** (**11:00 am PST**)  
**Recording Spec:** `1600×900` (16:9), 60 fps, OBS / browser capture, clean microphone voiceover, **no background music**, **no third-party trademarks**.

---

## Pre-Flight Setup (Before Hitting Record)

1. Boot QNX Neutrino 8.0 (`procnto-smp-instr`) in QEMU: `bash qnx/scripts/qemu_run.sh`
2. Inside the QNX guest: `/tmp/surggate_supervisor /tmp/surggate_rt 18944 18950 &`
3. Start the host workstation server: `python studio/server.py`
4. Open `http://127.0.0.1:8790` in Chrome at `1600×900` (`100%` zoom, full-screen `F11`), with both **Command Collision** and **Inject Tachycardia** initially **OFF**.
5. Open four browser tabs ready to switch cleanly with `Ctrl+1..4`:
   - Tab 1: `docs/visuals/01_architecture.svg`
   - Tab 2: `http://127.0.0.1:8790` (Live Workstation)
   - Tab 3: `http://127.0.0.1:8790/visuals/prediction_and_timing.html`
   - Tab 4: `http://127.0.0.1:8790/visuals/fault_recovery.html`
6. Have one WSL terminal split beside or ready on `Alt+Tab` showing `cat evidence/qnx_guest_inspect.txt` and `head -n 65 evidence/qnx_kernel_trace_excerpt.txt`.

---

## Shot-by-Shot Timeline & Voiceover

### 0:00–0:20 — Problem, Trust Boundary & Honest Scope (20 s)
- **On Screen:** Tab 1 (`docs/visuals/01_architecture.svg`). Cursor traces from left (`McSharry ECGSYN + synthetic coronary motion`) → `OpenIGTLink-compatible frames` → `Native QNX 8.0 controller` → `Simulated 3-DOF surgical instrument`.
- **Voiceover:**
  > "In beating-heart robotic interventions, a coronary vessel moves several millimeters per beat while teleoperated or AI-generated tool commands arrive with sensing and actuation lag. SurgGate-RT is a native QNX 8.0 motion-filtering prototype for a simulated surgical instrument. Every frame passes through an isolated QNX enforcement process before reaching a simulated actuator—in a physical robot, actuator drivers must be reachable only through this gate so enforcement cannot be bypassed."

### 0:20–1:10 — Genuine QNX 8.0 Execution & Proof 1: Geometric Exclusion (50 s)
- **On Screen:**
  - `0:20–0:32`: Briefly show terminal with `qcc -Vgcc_ntox86_64` build output and `evidence/qnx_guest_inspect.txt` (`QNX noname 8.0.0`, `cat /dev/surggate/arm`, and `pidin` showing `surggate_rt` thread 1 at `62f` `SCHED_FIFO` and thread 2 in `RECEIVE` on `/dev/surggate/arm`).
  - `0:32–0:52`: Switch to Tab 2 (`http://127.0.0.1:8790`). Click **Command Collision**. Left viewport flashes crimson (`−2.8` to `−3.5 mm INTRUSION — tip inside 4 mm vessel`); right viewport holds `+2.00 mm` with the 3D amber correction vector pushing the green corrected tip outside the 6 mm no-cut volume.
  - `0:52–1:10`: Click **Inject Tachycardia** (`72 → ~165 bpm`). Point to the first KPI card (`MIN TRUE CLEARANCE`) updating live across frames.
- **Voiceover:**
  > "The controller compiles with QNX SDP 8.0 `qcc`, attaches a POSIX resource manager at `/dev/surggate/arm`, and runs at `SCHED_FIFO` priority 62 inside QNX Neutrino 8.0. Both halves of this split viewport query the exact same QNX process on the exact same synthetic ECGSYN coronary frame, toggling only the fixture mode word. When I command a collision and inject a 165-beat-per-minute tachycardia, the raw command plunges over three millimeters inside the four-millimeter vessel on the left. On the right, QNX projects the tooltip along the amber vector to maintain the two-millimeter safety margin."

### 1:10–1:40 — Predictor Value, Dual-Sphere Union & Honest Residual Limit (30 s)
- **On Screen:** Switch to Tab 3 (`/visuals/prediction_and_timing.html`), highlighting the left trajectory panel and Proof 1 metrics.
- **Voiceover:**
  > "Over a thousand-frame evaluation against the true vessel position thirty milliseconds later, enabling the fixture cuts vessel intrusions from over six hundred frames down to thirty-five at rest and twelve under tachycardia. Because a fixed-gain alpha-beta tracker overshoots sharp R-wave peaks—giving 1.93 millimeters RMSE versus 1.21 for zero-order hold—our controller enforces the union of both the current measured sphere and the thirty-millisecond predicted sphere. That cuts two-millimeter margin breaches from 534 to 409 frames and prevents predictor lag from exposing the vessel during a sudden jump."

### 1:40–2:15 — Proof 3: SIGKILL Fault Detection, Simulated ESTOP & Kernel Trace (35 s)
- **On Screen:**
  - `1:40–1:58`: Switch to Tab 2 (`http://127.0.0.1:8790`). Click **Kill Controller**. Red banner briefly flashes (`CONTROLLER DOWN · actuator held in ESTOP`), bottom QNX console prints yellow `EVT FAULT_INJECT`, `EVT EXIT_DETECTED`, `EVT ACTUATOR_STATE=ESTOP`, `EVT RESPAWN`, and `RECOVERY TIME` KPI populates (`~88–120 ms to serving`).
  - `1:58–2:15`: Switch to Tab 4 (`/visuals/fault_recovery.html`) and flash `evidence/qnx_kernel_trace_excerpt.txt` showing `KER_CALL :SIGNAL_KILL/26` and `USREVENT` lines from `traceprinter`.
- **Voiceover:**
  > "Next, fault containment. Clicking Kill Controller injects SIGKILL into the active QNX controller while frames stream at 100 hertz. Measured on QNX `CLOCK_MONOTONIC`, the independent supervisor detects process exit in 3.6 milliseconds, clamps the simulated actuator state to ESTOP at 5.4 milliseconds, waits a deliberate 50-millisecond settle window, and respawns the controller, which resumes serving in 87.5 milliseconds and processes its first valid frame at 99.1 milliseconds. We verified this sequence directly in a QNX `procnto-smp-instr` kernel trace using `tracelogger` and `traceprinter`."

### 2:15–2:50 — Proof 2: Honest Scheduling Distribution, Limitations & Repo (35 s)
- **On Screen:**
  - `2:15–2:35`: Show right panel of Tab 3 (`/visuals/prediction_and_timing.html` — loaded 1 kHz wake-up lateness chart across 5 runs × 500 samples × 8 CPU hogs).
  - `2:35–2:50`: Show `README.md` top summary + QNX file map + GitHub URL (`https://github.com/prohle/surggate-rt`).
- **Voiceover:**
  > "Finally, we report timing honestly. Native Linux on the host computes this small arithmetic function faster than emulated QNX in QEMU—one microsecond versus nineteen microseconds median. And in our standalone one-kilohertz wake-up benchmark under eight CPU hogs, `SCHED_FIFO` priority 62 preempts guest hogs cleanly compared to default priority, while host WSL2 scheduling still dominates multi-millisecond QEMU tail jitter. An apples-to-apples OS jitter bound requires identical bare-metal hardware such as a Raspberry Pi 5. Every C source, JSON artifact, edge-case test, and QNX `.kev` trace is reproducible in our repository."
