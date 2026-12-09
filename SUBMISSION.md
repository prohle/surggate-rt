# SurgGate-RT — QNX Global Hackathon Submission Checklist

**Deadline:** **2026-12-15 2:00 pm EST** (11:00 am PST) · **Category:** Robotics & Medical · **Bonus target:** Best Use of QNX-specific Technologies

## Positioning (use this wording in the Devpost text and video)

"A reproducible QNX-native enforcement prototype for an instrument exclusion zone, with measured policy decisions and verifiable incident evidence." Simulated actuator and geometry; synthetic ECGSYN-driven vessel motion; QEMU timings; no certification claim.

## Claims removed or corrected (do not reintroduce)

- No claim that QNX computes faster (Linux is faster per frame in this setup) or has lower jitter (stored loaded-benchmark artifacts show no QNX advantage in the QEMU/WSL2 setup). The earlier "7.2x lower tail jitter" and "1.53 ms / 0 misses" figures are withdrawn.
- "Kalman" → constant-gain α–β predictor. "Validated heart model" → McSharry ECGSYN-driven synthetic coronary motion.
- The BEFORE/AFTER button is a display toggle; the measured fixture-on/off comparison is `evaluation/run_fixture_eval.py`.
- "E-STOP recovery" is process supervision plus a *simulated* actuator state; timeline measured in `evidence/fault_recovery.json`.
- TAVR animation is scripted in the browser and is not driven by the controller. Sensor pins in the UI are planned interfaces, not implemented.

## Eligibility and process

- [ ] Confirm entrant eligibility (18+, eligible country, no QNX/Devpost conflicts).
- [ ] Flip `prohle/surggate-rt` (currently **Private**) to Public before submitting: `gh repo edit prohle/surggate-rt --visibility public --accept-visibility-change-consequences`.
- [x] MIT `LICENSE`; CI workflow builds the Linux controller and runs unit tests plus the live edge-case suite against it.
- [x] Work created during the submission period; third-party material disclosed (PhysioNet ECGSYN model reference, OpenIGTLink framing, Three.js CDN).
- [x] Reference images/videos used for visual inspiration (`local/`) are **not** committed; no third-party trademarks in repo visuals.

## Evidence of genuine QNX 8.0 use (all reproducible with QNX SDP 8.0)

- [x] `qnx/build.sh` and `qnx/Makefile` build `surggate_rt`, `surggate_supervisor`, `rt_jitter_bench` with `qcc -Vgcc_ntox86_64` (no warnings).
- [x] Live run on QNX Neutrino 8.0 in QEMU: steerable-TAVR continuum catheter kinematics + coaxial balloon interlock, edge-case suite 9/9, fixture evaluation, SIGKILL recovery timeline with raw console excerpt.
- [x] Resource manager `/dev/surggate/arm`, `SCHED_FIFO` 62 (`evidence/qnx_guest_inspect.txt`), `ClockCycles()`, and instrumented microkernel `.kev` trace (`evidence/surggate.kev`, decoded in `evidence/qnx_kernel_trace_excerpt.txt`) — see README "Where the QNX-specific parts are".

## Video (under 3:00, public on YouTube, no trademarks or copyrighted music)

- [ ] 0:00–0:20 problem + architecture (`docs/visuals/01_architecture.svg`), labelled "simulated actuator".
- [ ] 0:20–1:10 fixture OFF vs ON on the same QNX process (large clearance numbers) — `02_fixture_before_after.png` view live.
- [ ] 1:10–1:40 prediction/measured evidence and honest limitation (`03_prediction_and_timing.png`).
- [ ] 1:40–2:15 SIGKILL → ESTOP → restart timeline with console output (`04_fault_recovery.png`).
- [ ] 2:15–2:50 loaded-benchmark result stated honestly, QNX-specific files, limitations, repo link.

## Devpost form

- [ ] English description with explicit QNX-evidence file/function list; exactly one category selected.
- [ ] Repo and video links verified logged-out before the deadline.
