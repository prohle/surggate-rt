"""Proof 3: controller failure is detected and handled — measured timeline, not a printed claim.

stream  : keeps sending valid frames (100 Hz) to the QNX controller port and logs every attempt.
analyze : combines the supervisor/controller EVT lines from the QNX console log (CLOCK_MONOTONIC ms,
          all from the same QNX clock) with the host-side stream log into evidence/fault_recovery.json.

Fault injection (on the QNX console):  slay -s SIGUSR1 surggate_supervisor
  -> supervisor logs EVT FAULT_INJECT, SIGKILLs the controller, logs detection + simulated actuator
     ESTOP, waits 50 ms, respawns; the controller writes actuator state RUN on its first valid frame.
"""

from __future__ import annotations

import json
import re
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from mcsharry_igtl import pack_openigtlink_transform  # noqa: E402

EVT = re.compile(r"EVT (\w+)(?:=(\w+))?[^\n]*?mono_ms=([0-9.]+)")


def stream(port: int, seconds: float, out: Path) -> None:
    t0 = time.perf_counter()
    i = 0
    with out.open("w", encoding="utf-8") as fh:
        while time.perf_counter() - t0 < seconds:
            ts = 50.0 + i * 0.01
            frame = pack_openigtlink_transform("ECGSYN_SYNTH_COR", 18.0, 12.0, 6.0, 18.0, 22.0, 0.0, ts=ts)
            rec = {"t_ms": round((time.perf_counter() - t0) * 1000.0, 2)}
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.25) as s:
                    s.sendall(frame)
                    buf = b""
                    while b"\n" not in buf:
                        ch = s.recv(4096)
                        if not ch:
                            break
                        buf += ch
                    r = json.loads(buf.decode("utf-8"))
                rec.update(ok=True, frames=r["frames"], clearance_mm=r["clearance_mm"])
            except Exception as exc:  # noqa: BLE001
                rec.update(ok=False, err=type(exc).__name__)
            fh.write(json.dumps(rec) + "\n")
            i += 1
            time.sleep(0.01)


def analyze(console_log: Path, stream_log: Path, out: Path) -> int:
    text = console_log.read_text(encoding="utf-8", errors="replace")
    events = [(m.group(1), m.group(2), float(m.group(3))) for m in EVT.finditer(text)]
    inj = [k for k, e in enumerate(events) if e[0] == "FAULT_INJECT"]
    if not inj:
        print("no FAULT_INJECT event found")
        return 1
    k0 = inj[-1]
    t0 = events[k0][2]
    want = ["FAULT_INJECT", "EXIT_DETECTED", "ACTUATOR_STATE", "RESPAWN", "SPAWNED", "CONTROLLER_START", "FIRST_VALID_FRAME"]
    timeline = []
    seen = set()
    for name, arg, t in events[k0:]:
        if name in want and name not in seen:
            seen.add(name)
            label = name + (f"={arg}" if arg else "")
            timeline.append({"event": label, "t_ms": round(t - t0, 3)})
    recs = [json.loads(l) for l in stream_log.read_text(encoding="utf-8").splitlines() if l.strip()]
    first_fail = next((r for r in recs if not r["ok"]), None)
    outage = None
    if first_fail:
        after = [r for r in recs if r["t_ms"] > first_fail["t_ms"] and r["ok"]]
        if after:
            outage = {
                "first_failed_request_host_ms": first_fail["t_ms"],
                "first_ok_request_after_host_ms": after[0]["t_ms"],
                "client_observed_outage_ms": round(after[0]["t_ms"] - first_fail["t_ms"], 1),
                "controller_frame_counter_after_restart": after[0]["frames"],
                "failed_requests": sum(1 for r in recs if not r["ok"]),
            }
    result = {
        "clock": "QNX CLOCK_MONOTONIC (supervisor and controller on the same guest)",
        "timeline_ms_from_fault_injection": timeline,
        "client_view": outage,
        "notes": [
            "Actuator is a SIMULATED state file (/tmp/actuator_state), not a hardware relay.",
            "The 50 ms respawn delay is a deliberate settle time in the supervisor.",
            "Runs in QEMU; timings are emulated-guest observations, not hardware figures.",
        ],
    }
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "stream":
        stream(int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4]))
    else:
        sys.exit(analyze(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))
