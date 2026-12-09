# SurgGate-RT — Deterministic Surgical Robot Arm Virtual-Fixture Controller on QNX 8.0

**QNX Global Hackathon Submission**  
**Category:** Robotics & Medical  
**Bonus Target:** Best Use of QNX-specific Technologies  
**Target OS:** QNX Neutrino RTOS 8.0 (`procnto-smp-instr`, QEMU x86_64) | **Toolchain:** QNX SDP 8.0 (`qcc -Vgcc_ntox86_64`)

---

## Overview

**SurgGate-RT** is an open-source, deterministic surgical robot arm virtual-fixture controller running natively on **QNX Neutrino 8.0**. It connects an open-source biophysical beating-heart model (**PhysioNet `ECGSYN` / McSharry et al. 2003 IEEE TBME**) over the industry-standard **OpenIGTLink v2** binary surgical protocol (`TRANSFORM` frames) into a native QNX 8.0 C control process (`/dev/surggate/arm`).

- **Open-Source Cardiac Motion Driver:** `cardiac/mcsharry_igtl.py` integrates the 3-ODE McSharry dynamical model (P-Q-R-S-T electrical/mechanical contraction, heart rate variability, respiratory drift, and live arrhythmia spikes) and packs standard 106-byte **OpenIGTLink v2 `TRANSFORM`** frames.
- **Dual-Target C Virtual-Fixture Kernel (`qnx/src/surggate_rt.c`):** Compiles from the **exact same C source** for both **QNX 8.0 (`qcc`)** and **Linux (`gcc`)** for an apples-to-apples side-by-side latency comparison.
  - 3-DOF surgical arm forward kinematics `(q1, q2, q3) -> tooltip (x, y, z)` in mm
  - 3D constant-velocity **Kalman cardiac motion predictor** (30 ms lookahead)
  - 3D signed-distance **no-cut virtual fixture** around the pulsing coronary artery (enforces `>= 2.0 mm` safety margin)
  - Native QNX 8.0 Resource Manager (`/dev/surggate/arm`), `SCHED_FIFO` Priority 62, and hardware `ClockCycles()` timing
- **Simulated 3D Surgical Arm & Beating-Heart Twin (`studio/`):** Three.js 3D viewport driven live by QNX 8.0 and Linux over OpenIGTLink v2, displaying the pulsing heart, coronary exclusion zone, articulated arm deflection, live McSharry ECG waveform, and observed p50/p99/max latency.

*(Scope note: Actuator state and 3D surgical arm geometry are simulated in software; timing figures are observed QEMU/WSL measurements, not hardware WCET certification.)*

---

## Build & Run (Reproducible on QNX 8.0 QEMU + Linux)

### 1. Cross-Compile for QNX 8.0 (`qcc`) and Linux (`gcc`)
```bash
source ~/qnx800/qnxsdp-env.sh
cd qnx
make all
# QNX 8.0 binary : qnx/build/qnx_x86_64/surggate_rt (/usr/lib/ldqnx-64.so.2)
# Linux binary   : qnx/build/linux/surggate_rt_linux
```

### 2. Run QNX 8.0 QEMU (`:18944`) and Linux (`:18945`) Side-by-Side
```bash
# On Linux host:
./qnx/build/linux/surggate_rt_linux 18945 &

# Inside QNX 8.0 QEMU (with hostfwd=tcp::18944-:18944):
/tmp/surggate_rt 18944 &
cat /dev/surggate/arm
```

### 3. Launch Three.js 3D Surgical Studio
```bash
python studio/server.py
# Open http://127.0.0.1:8790
```

---

## Verified Failure-Mode & Edge-Case Matrix (Live on QNX 8.0 QEMU)

| Failure Mode | How SurgGate-RT Handles It | Verified Result |
| :--- | :--- | :--- |
| **Arrhythmia Spike (`72 -> 165 BPM`)** | 30 ms Kalman cardiac motion predictor + 3D signed-distance virtual fixture | `min_clearance = 2.6 mm (>= 2.0 mm)` across 30 frames |
| **8-Thread CPU Contention (1 kHz loop)** | QNX 8.0 `SCHED_FIFO` Priority 62 vs. Linux `SCHED_OTHER` (same C source) | **QNX 8.0:** `1.53 ms` max, **`0` misses** vs. **Linux:** `11.08 ms` max, `1` miss |
| **Controller Crash (`SIGSEGV` / `SIGKILL`)** | QNX microkernel fault isolation + `surggate_supervisor` E-STOP & respawn | Caught `sig=11` & `sig=9`, clamped E-STOP, respawned cleanly |
| **`NaN` / `Inf` Sensor Corruption** | `isfinite()` guard before kinematics | Rejected with `non_finite_input`, `estop: 1` |
| **`dist == 0.0 mm` Singularity** | Deterministic `+Z` safe retraction (no divide-by-zero) | `deflected = 1`, `clearance = 2.0 mm` |
| **Truncated / Malformed OpenIGTLink Packet** | 200 ms `SO_RCVTIMEO` + header validation | Dropped cleanly; valid frames continue uninterrupted |

Run the full live edge-case suite yourself:
```bash
python tests/test_edge_cases.py
```

## Evidence of Genuine QNX 8.0 Use
- **QNX 8.0 Resource Manager & Real-Time Controller:** `qnx/src/surggate_rt.c` (`dispatch_create`, `resmgr_attach("/dev/surggate/arm")`, `iofunc_attr_init`, `SCHED_FIFO` Priority 62, `ClockCycles()`, `SYSPAGE_ENTRY(qtime)->cycles_per_sec`).
- **QNX 8.0 Build System:** `qnx/Makefile` (`qcc -Vgcc_ntox86_64`).

## License
MIT — see [LICENSE](LICENSE).
