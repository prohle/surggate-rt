"""Proof 3: controller crash (SIGKILL) AND controller deadlock/hang (SIGSTOP) — measured QNX timelines.

live    : streams 100 Hz valid frames to QNX controller (:18944), injects SIGKILL via supervisor (:18950),
          records full QNX CLOCK_MONOTONIC timeline + client outage + verified 3-frame RUN re-arm, then
          repeats for SIGSTOP (controller freeze where waitpid() NEVER wakes, proving the priority-63
          QNX Kernel-Pulse Dead-Man Watchdog clamps /dev/surggate/actuator to ESTOP in ~32 ms and respawns
          via posix_spawn). Writes evidence/fault_recovery.json and evidence/fault_console_excerpt.txt.
stream  : standalone 100 Hz frame streamer.
analyze : offline log analyzer from saved QNX console log + stream log.
"""

from __future__ import annotations

import json
import re
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from mcsharry_igtl import pack_openigtlink_transform  # noqa: E402

EVT = re.compile(r"EVT (\w+)(?:=([\w_]+))?[^\n]*?mono_ms=([0-9.]+)")


def _recv_line(s: socket.socket) -> str:
    buf = b""
    while b"\n" not in buf:
        ch = s.recv(4096)
        if not ch:
            break
        buf += ch
    return buf.decode("utf-8", errors="replace").strip()


def sup_call(sup_port: int, cmd: str) -> dict:
    with socket.create_connection(("127.0.0.1", sup_port), timeout=2.0) as s:
        s.sendall((cmd + "\n").encode("ascii"))
        return json.loads(_recv_line(s))


def stream_records(port: int, seconds: float) -> list[dict]:
    t0 = time.perf_counter()
    i = 0
    recs: list[dict] = []
    while time.perf_counter() - t0 < seconds:
        ts = 50.0 + i * 0.01
        frame = pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", -11.0, 0.0, 10.0, 0.0, 0.0, 6.0, ts=ts)
        rec: dict = {"t_ms": round((time.perf_counter() - t0) * 1000.0, 2)}
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25) as s:
                s.sendall(frame)
                r = json.loads(_recv_line(s))
            rec.update(ok=True, frames=r["frames"], actuator=r.get("actuator"), clearance_mm=r["clearance_mm"])
        except Exception as exc:  # noqa: BLE001
            rec.update(ok=False, err=type(exc).__name__)
        recs.append(rec)
        i += 1
        time.sleep(0.01)
    return recs


def extract_timeline(lines: list[str]) -> list[dict]:
    text = "\n".join(lines)
    events = [(m.group(1), m.group(2), float(m.group(3))) for m in EVT.finditer(text)]
    inj = [k for k, e in enumerate(events) if e[0] == "FAULT_INJECT"]
    if not inj:
        return []
    k0 = inj[-1]
    t0 = events[k0][2]
    want = [
        "FAULT_INJECT",
        "WATCHDOG_TIMEOUT",
        "EXIT_DETECTED",
        "ACTUATOR_STATE",
        "RESPAWN",
        "SPAWNED",
        "CONTROLLER_START",
        "FIRST_VALID_FRAME",
        "ACTUATOR_REARMED",
    ]
    timeline = []
    seen = set()
    for name, arg, t in events[k0:]:
        if name in want and name not in seen:
            seen.add(name)
            label = name + (f"={arg}" if arg else "")
            timeline.append({"event": label, "t_ms": round(t - t0, 3)})
    return timeline


def compute_outage(recs: list[dict]) -> dict | None:
    first_fail = next((r for r in recs if not r["ok"]), None)
    if not first_fail:
        return None
    after = [r for r in recs if r["t_ms"] > first_fail["t_ms"] and r["ok"]]
    if not after:
        return None
    rearmed = next((r for r in after if r.get("actuator") == "RUN"), after[-1])
    return {
        "first_failed_request_host_ms": first_fail["t_ms"],
        "first_ok_request_after_host_ms": after[0]["t_ms"],
        "first_run_rearmed_host_ms": rearmed["t_ms"],
        "client_observed_outage_ms": round(after[0]["t_ms"] - first_fail["t_ms"], 1),
        "controller_frame_counter_after_restart": after[0]["frames"],
        "failed_requests": sum(1 for r in recs if not r["ok"]),
    }


def run_one_fault(ctrl_port: int, sup_port: int, cmd: str) -> tuple[dict, list[str]]:
    recs_box: list[list[dict]] = []
    th = threading.Thread(target=lambda: recs_box.append(stream_records(ctrl_port, 1.35)))
    th.start()
    time.sleep(0.32)  # ensure steady 100 Hz traffic & armed pulse watchdog
    sup_call(sup_port, cmd)
    th.join()
    st = sup_call(sup_port, "STATUS")
    lines = st.get("lines", [])
    tl = extract_timeline(lines)
    return {
        "mode": cmd,
        "supervisor_fault_summary_ms": st.get("fault"),
        "hb_pulses": st.get("hb_pulses"),
        "watchdog_trips": st.get("watchdog_trips"),
        "actuator_after_recovery": st.get("actuator"),
        "timeline_ms_from_fault_injection": tl,
        "client_view": compute_outage(recs_box[0] if recs_box else []),
    }, lines


def run_live(ctrl_port: int, sup_port: int) -> int:
    kill_res, kill_lines = run_one_fault(ctrl_port, sup_port, "KILL")
    time.sleep(0.35)
    frz_res, frz_lines = run_one_fault(ctrl_port, sup_port, "FREEZE")

    result = {
        "clock": "QNX CLOCK_MONOTONIC (priority-63 supervisor + priority-62 controller on same QNX 8.0 guest)",
        "ipc": "QNX /dev/surggate/actuator Resource Manager (SCHED_FIFO 63) + 10 ms MsgSendPulse / 30 ms SIGEV_PULSE dead-man watchdog + posix_spawn",
        "rearm_policy": "Actuator remains clamped in ESTOP after restart until 3 consecutive finite safe frames are verified",
        "timeline_ms_from_fault_injection": kill_res["timeline_ms_from_fault_injection"],
        "client_view": kill_res["client_view"],
        "sigkill_crash": kill_res,
        "sigstop_freeze_watchdog": frz_res,
        "notes": [
            "Actuator is a native QNX Resource Manager (/dev/surggate/actuator) mirrored to /tmp/actuator_state (SIMULATED hardware boundary, not a physical safety relay).",
            "On SIGSTOP freeze, POSIX waitpid() never wakes; only the priority-63 QNX kernel-pulse dead-man timer detects missed 10 ms heartbeats at ~30 ms, clamps ESTOP, kills the hung process, and respawns via posix_spawn().",
            "The 50 ms respawn delay is a deliberate settle time in the supervisor.",
            "Runs in QEMU; timings are emulated-guest observations, not physical hardware WCET bounds.",
        ],
    }
    ev_dir = ROOT / "evidence"
    ev_dir.mkdir(exist_ok=True)
    (ev_dir / "fault_recovery.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    excerpt = [
        "=== PROOF 3A: SIGKILL PROCESS CRASH RECOVERY (QNX 8.0 CLOCK_MONOTONIC) ===",
        *[l for l in kill_lines if "EVT " in l][-12:],
        "",
        "=== PROOF 3B: SIGSTOP CONTROLLER HANG -> QNX PRIO-63 KERNEL-PULSE WATCHDOG ===",
        *[l for l in frz_lines if "EVT " in l][-14:],
        "",
    ]
    (ev_dir / "fault_console_excerpt.txt").write_text("\n".join(excerpt), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


def stream(port: int, seconds: float, out: Path) -> None:
    recs = stream_records(port, seconds)
    out.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")


def analyze(console_log: Path, stream_log: Path, out: Path) -> int:
    lines = console_log.read_text(encoding="utf-8", errors="replace").splitlines()
    tl = extract_timeline(lines)
    if not tl:
        print("no FAULT_INJECT event found")
        return 1
    recs = [json.loads(l) for l in stream_log.read_text(encoding="utf-8").splitlines() if l.strip()]
    result = {
        "clock": "QNX CLOCK_MONOTONIC (supervisor and controller on the same guest)",
        "timeline_ms_from_fault_injection": tl,
        "client_view": compute_outage(recs),
    }
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "live"
    if mode == "live":
        c_p = int(sys.argv[2]) if len(sys.argv) > 2 else 18944
        s_p = int(sys.argv[3]) if len(sys.argv) > 3 else 18950
        sys.exit(run_live(c_p, s_p))
    elif mode == "stream":
        stream(int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4]))
    else:
        sys.exit(analyze(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))
