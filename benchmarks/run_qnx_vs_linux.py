"""Reproducible side-by-side OpenIGTLink v2 benchmark: QNX 8.0 QEMU (:18944) vs. WSL Linux (:18945)."""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402


def _send(port: int, frame: bytes) -> dict:
    with socket.create_connection(("127.0.0.1", port), timeout=1.5) as s:
        s.sendall(frame)
        return json.loads(s.recv(4096).decode("utf-8"))


def _pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(len(s) * p))], 2) if s else 0.0


def main(n: int = 100) -> int:
    heart = McSharryHeartModel(base_bpm=72.0)
    qnx_lats, lin_lats = [], []
    qnx_deflects, lin_deflects = 0, 0

    for i in range(n):
        if i == n // 2:
            heart.arrhythmia_active = True
        c = heart.step(0.01)
        frame = pack_openigtlink_transform("ECGSYN_SYNTH_COR", c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm, 18.0, 22.0, 0.0, ts=c.t_sec)
        qr = _send(18944, frame)
        lr = _send(18945, frame)
        qnx_lats.append(float(qr["latency_us"]))
        lin_lats.append(float(lr["latency_us"]))
        qnx_deflects += int(qr["deflected"])
        lin_deflects += int(lr["deflected"])

    summary = {
        "frames": n,
        "protocol": "OpenIGTLink v2 TRANSFORM (106 bytes)",
        "cardiac_model": "McSharry ECGSYN-driven synthetic coronary motion (not a validated mechanical model)",
        "metric": "controller compute time per frame (decode -> correction); QNX emulated in QEMU, Linux native WSL2; not a WCET, not end-to-end",
        "qnx_8_0_qemu_emulated": {
            "p50_us": _pct(qnx_lats, 0.50),
            "p95_us": _pct(qnx_lats, 0.95),
            "p99_us": _pct(qnx_lats, 0.99),
            "max_us": round(max(qnx_lats), 2),
            "deflections": qnx_deflects,
            "pred_rms_mm": qr.get("pred_rms_mm"),
        },
        "wsl2_linux_native": {
            "p50_us": _pct(lin_lats, 0.50),
            "p95_us": _pct(lin_lats, 0.95),
            "p99_us": _pct(lin_lats, 0.99),
            "max_us": round(max(lin_lats), 2),
            "deflections": lin_deflects,
        },
    }
    out = ROOT / "benchmarks" / "latest_benchmark.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
