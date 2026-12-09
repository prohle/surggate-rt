"""Proof 1: does the correction prevent geometric intrusion, and what does the 30 ms predictor add?

Streams the SAME ECGSYN-driven synthetic vessel trajectory (normal rhythm and tachycardia) to the same
controller process three times, toggling only two mode words:
  A  fixture OFF                      (commanded tip is applied as-is)
  B  fixture ON, no prediction        (exclusion volume around the measured position only)
  C  fixture ON, alpha-beta +30 ms    (exclusion volume around measured AND predicted positions)
Ground truth: the vessel position 30 ms after each frame (actuation delay assumption), taken from the
trajectory itself. "True clearance" = |effective tip - true future vessel centre| - 4 mm vessel radius.

usage: python evaluation/run_fixture_eval.py [port ...]   (default: 18944 18945)
"""

from __future__ import annotations

import json
import math
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402

DT = 0.01
LOOKAHEAD_FRAMES = 3  # 30 ms
FRAMES = 1000
VESSEL_R = 4.0
MARGIN = 2.0
JOINTS = (-34.0, 3.5, 0.5)  # steerable flex-sheath deflected toward the Left Coronary Ostium envelope


def _recv_json(s: socket.socket) -> dict:
    buf = b""
    while b"\n" not in buf:
        ch = s.recv(4096)
        if not ch:
            break
        buf += ch
    return json.loads(buf.decode("utf-8"))


def send(port: int, frame: bytes) -> dict:
    with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
        s.sendall(frame)
        return _recv_json(s)


def trajectory(tachy: bool):
    h = McSharryHeartModel(base_bpm=72.0)
    h.arrhythmia_active = tachy
    for _ in range(300):  # settle the ODE
        h.step(DT)
    return [h.step(DT) for _ in range(FRAMES + LOOKAHEAD_FRAMES)]


def stats(vals):
    n = len(vals)
    return {
        "n": n,
        "rmse": round(math.sqrt(sum(v * v for v in vals) / n), 3),
        "max": round(max(vals), 3),
    }


def run_mode(port: int, traj, fixture: bool, predict: bool, ts_base: float):
    true_clr, pred_err, corr = [], [], []
    with socket.create_connection(("127.0.0.1", port), timeout=3.0) as s:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        for i in range(FRAMES):
            c = traj[i]
            fut = traj[i + LOOKAHEAD_FRAMES]
            f = pack_openigtlink_transform(
                "ECGSYN_SYNTH_COR", c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm,
                JOINTS[0], JOINTS[1], JOINTS[2], ts=ts_base + i * DT,
                fixture_enabled=fixture, predict=predict,
            )
            s.sendall(f)
            r = _recv_json(s)
            eff = r["safe_tip"] if fixture else r["tip"]
            fv = (fut.vessel_x_mm, fut.vessel_y_mm, fut.vessel_z_mm)
            true_clr.append(math.dist(eff, fv) - VESSEL_R)
            p = r["pred_vessel"] if predict else r["meas_vessel"]
            pred_err.append(math.dist(p, fv))
            corr.append(r["corr_mm"])
    return {
        "min_true_clearance_mm": round(min(true_clr), 2),
        "frames_inside_vessel": sum(1 for v in true_clr if v < 0.0),
        "frames_inside_margin": sum(1 for v in true_clr if v < MARGIN),
        "mean_correction_mm": round(sum(corr) / len(corr), 2),
        "max_correction_mm": round(max(corr), 2),
        "position_error_to_future_vessel_mm": stats(pred_err),
        "series": {"true_clearance_mm": [round(v, 2) for v in true_clr]},
    }


def main() -> int:
    ports = [int(a) for a in sys.argv[1:]] or [18944, 18945]
    out = {
        "definition": {
            "vessel_radius_mm": VESSEL_R, "margin_mm": MARGIN, "frames": FRAMES, "frame_dt_ms": DT * 1000,
            "lookahead_ms": LOOKAHEAD_FRAMES * DT * 1000,
            "true_clearance": "|effective tip - vessel position 30 ms later| - vessel radius",
            "trajectory": "McSharry ECGSYN-driven SYNTHETIC coronary motion (test signal, not a validated mechanical model)",
            "joints_deg_deg_mm": JOINTS,
            "modes": {
                "A": "fixture OFF",
                "B": "fixture ON, no prediction (static 6.0 mm exclusion on measured ostium)",
                "C": "fixture ON, quasi-periodic + alpha-beta +30 ms predictor + CBF reachable-set margin",
            },
        },
        "results": {},
    }
    for port in ports:
        try:
            os_name = send(port, pack_openigtlink_transform("ECGSYN_SYNTH_COR", 18, 12, 6, *JOINTS, ts=1.0))["os"]
        except OSError:
            print(f"port {port}: not reachable, skipped")
            continue
        res = {}
        for scen, tachy in (("normal_72bpm", False), ("tachycardia", True)):
            traj = trajectory(tachy)
            base = 10000.0 * (1 + len(res))
            res[scen] = {
                "A_fixture_off": run_mode(port, traj, False, True, base),
                "B_fixture_on_no_prediction": run_mode(port, traj, True, False, base + 2000),
                "C_fixture_on_prediction": run_mode(port, traj, True, True, base + 4000),
            }
        out["results"][f"{os_name}:{port}"] = res
        print(f"== {os_name} (:{port})")
        for scen, modes in res.items():
            for name, m in modes.items():
                print(f"  {scen:<13} {name:<28} min_true_clr={m['min_true_clearance_mm']:>6} mm  inside_vessel={m['frames_inside_vessel']:>4}  "
                      f"inside_margin={m['frames_inside_margin']:>4}  pos_err rmse={m['position_error_to_future_vessel_mm']['rmse']} "
                      f"max={m['position_error_to_future_vessel_mm']['max']}")
    dest = ROOT / "evidence"
    dest.mkdir(exist_ok=True)
    (dest / "fixture_eval.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("wrote evidence/fixture_eval.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
