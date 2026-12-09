# SurgGate-RT — QNX Global Hackathon Submission Checklist

**Deadline:** **2026-12-15 2:00 pm EST** (11:00 am PST) · **Category:** Robotics & Medical · **Bonus target:** Best Use of QNX-specific Technologies

## Positioning (use this wording in the Devpost text and video)

"A reproducible QNX 8.0 Simplex safety-gate prototype for AI-assisted steerable transcatheter heart-valve surgery, enforcing a quasi-periodic Control Barrier Function (CBF) coronary exclusion envelope, coaxial deployment interlock, and priority-63 kernel-pulse dead-man watchdog." Simulated anatomy, AI visual-servoing policy, and 4-axis CRTK actuator plant; synthetic ECGSYN-driven LCA ostium motion; QEMU timings; no certification or WCET claim.

## Honesty guardrails (strictly enforced across code, UI, and docs)

- No claim that QNX computes arithmetic faster (Linux is faster per frame in this setup: `~1 µs` native vs `~19–48 µs` in QEMU) or has lower host-level tail jitter in QEMU/WSL2 (20 stored runs under `benchmarks/results/`).
- Predictor is named precisely: **160-sample quasi-periodic cardiac cycle-template + slew-clamped α–β predictor + Control Barrier Function (CBF) reachable-set margin** (never mislabeled as a covariance-tracking Kalman filter).
- Anatomy & motion are named precisely: **McSharry ECGSYN-driven synthetic Left Coronary Ostium (LCA) trajectory** and **simulated 4-axis CRTK robotic catheter carriage**.
- Safe-state boundary is named precisely: native QNX `/dev/surggate/actuator` Resource Manager mirrored to `/tmp/actuator_state` driving a **simulated** brake & fast-vent solenoid boundary (not a physical hardware safety relay).
- OpenIGTLink v2 106-byte `TRANSFORM` application-specific float packing is explicitly disclosed in C headers, Python docstrings, and `README.md`.

## Eligibility and process

- [ ] Confirm entrant eligibility (18+, eligible country, no BlackBerry/QNX/Devpost conflicts) — currently `UNVERIFIED`; entrant resolves before **2026-12-14 6:00 pm EST**.
- [ ] Flip `prohle/surggate-rt` (currently **Private** by entrant choice) to Public before submitting on **2026-12-15 2:00 pm EST**: `gh repo edit prohle/surggate-rt --visibility public --accept-visibility-change-consequences`.
- [x] MIT `LICENSE`; GitHub Actions CI builds the Linux binaries (`0` warnings) and runs `4/4` unit tests plus `10/10` live edge-case checks on push.
- [x] Work created during the submission period; third-party material disclosed (PhysioNet McSharry ECGSYN ODE reference, Webster & Jones continuum kinematics reference, OpenIGTLink v2 framing, Three.js CDN).
- [x] Reference images/videos in `local/` are gitignored and **not** committed; zero third-party medical-device trademarks in code, UI, or visuals.

## Evidence of genuine QNX 8.0 use (all reproducible with QNX SDP 8.0)

- [x] `qnx/build.sh` and `qnx/Makefile` compile `surggate_rt`, `surggate_supervisor`, and `rt_jitter_bench` with `qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra` (**0 warnings**).
- [x] Live run on QNX Neutrino 8.0 (`procnto-smp-instr`) in QEMU: dual QNX Resource Managers (`/dev/surggate/arm` at `SCHED_FIFO` 62 and `/dev/surggate/actuator` at `SCHED_FIFO` 63), `10 ms` `MsgSendPulse` / `30 ms` `SIGEV_PULSE` dead-man watchdog, `posix_spawn()`, `11/11` live QNX edge cases, Proof 1 (`0/1000` ostial intrusions at 72 bpm, `1/1000` in 165 bpm tachycardia), and Proof 3 dual `SIGKILL` (`14.9 ms` ESTOP) + `SIGSTOP` pulse-watchdog (`22.6 ms` ESTOP) recovery timelines.
- [x] Authentic QNX 8.0 `.kev` kernel trace (`evidence/surggate.kev`, decoded via `traceprinter` in `evidence/qnx_kernel_trace_excerpt.txt`) and live guest inspection (`evidence/qnx_guest_inspect.txt` showing `cat /dev/surggate/arm`, `cat /dev/surggate/actuator`, and `pidin` `62f` / `63f` threads).

## Video (under 3:00, public on YouTube, no trademarks or copyrighted music)

- [ ] 0:00–0:20 Simplex AI problem + architecture (`docs/visuals/01_architecture.svg`), labelled "simulated actuator".
- [ ] 0:20–1:10 Untrusted AI contrast-dropout hallucination vs QNX 8.0 CBF deflection + coaxial 24 mm CoCr valve deployment inside the cut-away 3D heart (`02_fixture_before_after.png`, `06_coaxial_valve_deployed.png`).
- [ ] 1:10–1:40 Quasi-periodic + CBF +30 ms proof (`0/1000` at 72 bpm, 34–42% lower RMSE) (`03_prediction_and_timing.png`).
- [ ] 1:40–2:15 Dual `SIGKILL` crash (`14.9 ms`) AND `SIGSTOP` deadlock QNX kernel-pulse watchdog (`22.6 ms`) timelines + `.kev` kernel trace (`04_fault_recovery.png`).
- [ ] 2:15–2:50 Honest QEMU/WSL2 loaded scheduling benchmark, QNX-specific primitives, limitations, and repo link.

## Devpost form

- [ ] English description (`docs/devpost_submission.md`) with explicit QNX-evidence file/function list; select `Robotics & Medical` category + `Best Use of QNX-specific Technologies` bonus.
- [ ] Public GitHub repo and public YouTube video links verified logged-out before **2026-12-15 2:00 pm EST**.
