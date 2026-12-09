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
- **On Screen:** Tab 1 (`docs/visuals/01_architecture.svg`). Cursor traces from left (`McSharry ECGSYN + Aortic Root`) → `OpenIGTLink v2 TRANSFORM frames` → `QNX 8.0 controller (surggate_rt)` → `Simulated CRTK Catheter Drive & Cut-Away Aortic Valve`.
- **Voiceover:**
  > "During robotic-assisted transcatheter aortic valve replacement on a beating heart, the Left Coronary Ostium moves millimeters every cycle just above the calcified aortic annulus. Off-axis catheter deflection or premature balloon expansion risks fatal coronary occlusion. SurgGate-RT is a native QNX 8.0 motion-filtering and deployment-interlock prototype driving a simulated 4-axis CRTK robotic catheter carriage—in physical hardware, servo drives and balloon solenoids must be reachable only through this QNX gate."

### 0:20–1:10 — Genuine QNX 8.0 Execution & Proof 1: Ostial Exclusion + Valve Deployment (50 s)
- **On Screen:**
  - `0:20–0:32`: Briefly show terminal with `qcc -Vgcc_ntox86_64` build output and `evidence/qnx_guest_inspect.txt` (`QNX noname 8.0.0`, `cat /dev/surggate/arm` showing `continuum_steerable_catheter`, and `pidin` showing `62f` `SCHED_FIFO`).
  - `0:32–0:54`: Switch to Tab 2 (`http://127.0.0.1:8790`). Click **Command Ostial Collision** and **Deploy Heart Valve (6 atm)**, then **Inject Tachycardia**. Left viewport shows the unfiltered 14F steerable sheath plunging into the beating Left Coronary Ostium and inflating an unguarded 6 atm balloon; right viewport shows QNX steering the catheter along the 3D amber vector (`+2.00 mm` clearance) and inhibiting balloon expansion (`0.0 atm`).
  - `0:54–1:10`: Click **Command Ostial Collision** OFF to return coaxially to the native 3-cusp calcified aortic annulus `(0,0,0)`—watch QNX release the interlock, inflate the dog-bone balloon to `6.0 atm`, and expand the 24 mm 72-strut cobalt-chromium tri-leaflet heart valve!
- **Voiceover:**
  > "Compiled with QNX SDP 8.0 `qcc` at `SCHED_FIFO` priority 62 with a POSIX resource manager at `/dev/surggate/arm`, our controller models continuum pull-wire catheter kinematics in the human aortic-root frame. Both halves of this coronal cut-away heart query the same QNX process on the same frame. When I command an off-axis bend into the Left Coronary Ostium with 6-atmosphere deployment and tachycardia, the unguarded left view occludes the ostium, while QNX on the right deflects the pull-wire pose to two-millimeter clearance and locks balloon pressure at zero. Returning coaxially to the annulus releases the interlock and expands the 24-millimeter cobalt-chromium tri-leaflet valve."

### 1:10–1:40 — Predictor Value, Dual-Sphere Union & Honest Residual Limit (30 s)
- **On Screen:** Switch to Tab 3 (`/visuals/prediction_and_timing.html`), highlighting the left trajectory panel and Proof 1 table.
- **Voiceover:**
  > "Across one thousand frames against the true ostium position thirty milliseconds later—matching our simulated thirty-millisecond servo lag—the QNX gate cuts ostial intrusions from 141 to 25 frames at rest and 160 to 6 under tachycardia. Although fixed-gain alpha-beta overshoot yields higher position RMSE than zero-order hold, enforcing the union of both measured and predicted spheres cuts two-millimeter margin breaches nearly in half—from 637 to 345 frames—and prevents predictor lag from exposing the ostium during a sudden jump."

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
