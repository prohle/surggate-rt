"""SurgGate-RT Studio Server — Streams PhysioNet McSharry ODE + OpenIGTLink v2 to QNX 8.0 & Linux."""

from __future__ import annotations

import json
import os
import socket
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

CARDIAC_DIR = Path(__file__).resolve().parent.parent / "cardiac"
sys.path.insert(0, str(CARDIAC_DIR))

from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402

STUDIO_DIR = Path(__file__).resolve().parent
QNX_ADDR = ("127.0.0.1", int(os.environ.get("SURGGATE_QNX_PORT", "18944")))
LINUX_ADDR = ("127.0.0.1", int(os.environ.get("SURGGATE_LINUX_PORT", "18945")))

HEART = McSharryHeartModel(base_bpm=72.0)
JOINTS = {"q1": 18.0, "q2": 22.0, "q3": 0.0}
QNX_LATS: list[float] = []
LINUX_LATS: list[float] = []


def _send_igtl(addr: tuple[str, int], frame: bytes) -> dict:
    try:
        with socket.create_connection(addr, timeout=1.0) as s:
            s.sendall(frame)
            raw = s.recv(1024).decode("utf-8", errors="replace").strip()
            return json.loads(raw)
    except Exception as exc:
        return {"error": str(exc), "latency_us": 0.0, "clearance_mm": 0.0, "deflected": 0, "breaches": 0}


def _stats(vals: list[float]) -> dict:
    if not vals:
        return {"p50": 0.0, "p99": 0.0, "max": 0.0, "n": 0}
    s = sorted(vals[-200:])
    return {
        "p50": round(s[len(s) // 2], 2),
        "p99": round(s[min(len(s) - 1, int(len(s) * 0.99))], 2),
        "max": round(s[-1], 2),
        "n": len(s),
    }


class SurgGateHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send(self, code: int, body: bytes, ct: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, (STUDIO_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/heart.html":
            self._send(200, (STUDIO_DIR / "heart.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/api/tick":
            c = HEART.step(dt=0.02)
            frame = pack_openigtlink_transform(
                "PhysioNet_ECGSYN", c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm,
                JOINTS["q1"], JOINTS["q2"], JOINTS["q3"],
            )
            qnx_res = _send_igtl(QNX_ADDR, frame)
            lin_res = _send_igtl(LINUX_ADDR, frame)
            if "error" not in qnx_res:
                QNX_LATS.append(float(qnx_res.get("latency_us", 0.0)))
            if "error" not in lin_res:
                LINUX_LATS.append(float(lin_res.get("latency_us", 0.0)))
            payload = {
                "cardiac": c.__dict__,
                "joints": JOINTS,
                "qnx": qnx_res,
                "linux": lin_res,
                "qnx_stats": _stats(QNX_LATS),
                "linux_stats": _stats(LINUX_LATS),
            }
            self._send(200, json.dumps(payload).encode("utf-8"))
            return
        self._send(404, b'{"error":"not found"}')

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        if path == "/api/arrhythmia":
            HEART.arrhythmia_active = not HEART.arrhythmia_active
            self._send(200, json.dumps({"arrhythmia": HEART.arrhythmia_active}).encode("utf-8"))
            return
        if path == "/api/joints":
            for k in ("q1", "q2", "q3"):
                if k in body:
                    JOINTS[k] = float(body[k])
            self._send(200, json.dumps(JOINTS).encode("utf-8"))
            return
        self._send(404, b'{"error":"not found"}')


def main() -> None:
    port = int(os.environ.get("SURGGATE_UI_PORT", "8790"))
    server = HTTPServer(("127.0.0.1", port), SurgGateHandler)
    print(f"[SurgGate-RT Studio] http://127.0.0.1:{port} | QNX={QNX_ADDR} | Linux={LINUX_ADDR}")
    server.serve_forever()


if __name__ == "__main__":
    main()
