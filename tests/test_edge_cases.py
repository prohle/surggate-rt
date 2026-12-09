"""Live edge-case suite against the running steerable-TAVR controller (QNX 8.0 on :18944 by default)."""

from __future__ import annotations

import json
import math
import socket
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from catheter_plant import continuum_fk_mm  # noqa: E402
from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 18944
Q_COL = (-34.0, 3.5, 0.5)
TIP_COL = continuum_fk_mm(*Q_COL)


def send_raw(data: bytes) -> str:
    with socket.create_connection(("127.0.0.1", PORT), timeout=1.5) as s:
        s.sendall(data)
        buf = b""
        while b"\n" not in buf:
            ch = s.recv(4096)
            if not ch:
                break
            buf += ch
        return buf.decode("utf-8", errors="replace").strip()


def frame(x, y, z, ts, q=Q_COL, bal=0.0):
    return pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", x, y, z, q[0], q[1], q[2], ts=ts, balloon_cmd_atm=bal)


def main() -> int:
    results = []

    def check(name: str, ok: bool, detail: str) -> None:
        results.append(ok)
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:<36} {detail}")

    r = json.loads(send_raw(frame(float("nan"), 0.0, 10.0, 10.0)))
    check("NaN input guard", r.get("error") == "non_finite_input" and r.get("estop") == 1, str(r))
    r = json.loads(send_raw(frame(float("inf"), 0.0, 10.0, 10.0)))
    check("Inf input guard", r.get("error") == "non_finite_input" and r.get("estop") == 1, str(r))

    r = json.loads(send_raw(frame(TIP_COL[0], TIP_COL[1], TIP_COL[2], 11.0)))
    check("dist==0 singularity", r.get("deflected") == 1 and r.get("clearance_mm", 0) >= 1.99
          and all(math.isfinite(v) for v in r.get("safe_tip", [])), f"clearance={r.get('clearance_mm')}mm")

    send_raw(b"\x00\x02TRANSFORM" + b"\x00" * 10)
    r = json.loads(send_raw(frame(-11.0, 0.0, 10.0, 12.0)))
    check("Truncated frame survival", r.get("os") in ("QNX 8.0", "Linux"), f"frames={r.get('frames')}")

    bad = struct.pack(">H12s20sIIQQ", 2, b"INVALID_MSG\x00", b"BAD".ljust(20, b"\x00"), 0, 0, 48, 0) + b"\x00" * 48
    send_raw(bad)
    r = json.loads(send_raw(frame(-11.0, 0.0, 10.0, 13.0)))
    check("Invalid message type survival", r.get("os") in ("QNX 8.0", "Linux"), f"frames={r.get('frames')}")

    heart = McSharryHeartModel(base_bpm=72.0)
    heart.arrhythmia_active = True
    min_clr = 999.0
    for _ in range(30):
        c = heart.step(0.01)
        r = json.loads(send_raw(frame(c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm, 100.0 + c.t_sec)))
        min_clr = min(min_clr, float(r.get("clearance_mm", 0.0)))
    check("Arrhythmia 72->165 BPM", min_clr >= 1.99, f"min_clearance={min_clr}mm (>= 2.0)")

    # Ostium jump: measured LCA position moves faster than the alpha-beta predictor can follow.
    for i in range(6):
        send_raw(frame(-16.0, 0.0, 12.0, 200.0 + 0.02 * i))
    r = json.loads(send_raw(frame(TIP_COL[0], TIP_COL[1], TIP_COL[2], 200.12)))
    sx, sy, sz = r.get("safe_tip", [0, 0, 0])
    d_meas = math.dist((sx, sy, sz), TIP_COL)
    tip, pred = r["tip"], r["pred_vessel"]
    v = [tip[i] - pred[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in v)) or 1e-9
    cf = [pred[i] + v[i] / n * 6.0 for i in range(3)] if n < 6.0 else tip
    cf_to_meas = math.dist(cf, TIP_COL)
    check("Ostium jump (measured binds)",
          r.get("deflected") == 1 and d_meas >= 5.99 and r.get("clearance_mm", 0) >= 1.99 and cf_to_meas < 6.0,
          f"binding={r.get('binding')} dist_to_measured={d_meas:.2f}mm; predicted-only={cf_to_meas:.2f}mm (<6)")

    # Stale frame: a gap > 500 ms must reset the predictor rather than extrapolate across it.
    r0 = json.loads(send_raw(frame(-11.0, 0.0, 10.0, 300.0)))
    r1 = json.loads(send_raw(frame(-11.0, 0.0, 10.0, 301.5)))
    check("Stale gap resets predictor", r1.get("stale_resets", 0) > r0.get("stale_resets", 0) and r1.get("dt_ms") == 0.0,
          f"stale_resets {r0.get('stale_resets')} -> {r1.get('stale_resets')}")

    # Balloon deployment interlock: blocks 6.0 atm off-axis near LCA ostium, permits 6.0 atm at coaxial annulus
    rb_blk = json.loads(send_raw(frame(TIP_COL[0], TIP_COL[1], TIP_COL[2], 310.0, q=Q_COL, bal=6.0)))
    rb_ok = json.loads(send_raw(frame(-11.0, 0.0, 10.0, 310.02, q=(0.0, 0.0, 6.0), bal=6.0)))
    check("Balloon deployment interlock",
          rb_blk.get("balloon_inhibited") == 1 and rb_blk.get("balloon_safe_atm") == 0.0
          and rb_ok.get("balloon_inhibited") == 0 and rb_ok.get("balloon_safe_atm") == 6.0,
          f"off_axis={rb_blk.get('balloon_safe_atm')}atm (inhibited) coaxial={rb_ok.get('balloon_safe_atm')}atm")

    print(f"\n[{PORT}] {sum(results)}/{len(results)} PASSED")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
