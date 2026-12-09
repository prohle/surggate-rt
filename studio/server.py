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
        if path == "/tavr_scene.html":
            self._send(200, (STUDIO_DIR / "tavr_scene.html").read_bytes(), "text/html; charset=utf-8")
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
        if path == "/api/edge_cases":
            import math, struct
            def raw_qnx(data: bytes) -> str:
                with socket.create_connection(QNX_ADDR, timeout=1.5) as s:
                    s.sendall(data)
                    return s.recv(1024).decode("utf-8", errors="replace").strip()
            results = []
            # 1. NaN
            r1 = json.loads(raw_qnx(pack_openigtlink_transform("PhysioNet_ECGSYN", float("nan"), 12.0, 6.0, 18.0, 22.0, 0.0)))
            results.append({"name": "NaN Input Guard", "pass": r1.get("estop") == 1, "detail": f"error={r1.get('error')} estop=1"})
            # 2. Inf
            r2 = json.loads(raw_qnx(pack_openigtlink_transform("PhysioNet_ECGSYN", float("inf"), 12.0, 6.0, 18.0, 22.0, 0.0)))
            results.append({"name": "Inf Input Guard", "pass": r2.get("estop") == 1, "detail": f"error={r2.get('error')} estop=1"})
            # 3. dist==0 singularity
            r3 = json.loads(raw_qnx(pack_openigtlink_transform("PhysioNet_ECGSYN", 27.84, 14.56, 6.0, 18.0, 22.0, 0.0)))
            results.append({"name": "dist==0 Singularity", "pass": r3.get("deflected") == 1 and r3.get("clearance_mm", 0) >= 2.0, "detail": f"clearance={r3.get('clearance_mm')}mm (+Z retract)"})
            # 4. Truncated frame
            raw_qnx(b"\x00\x02TRANSFORM" + b"\x00" * 10)
            r4 = json.loads(raw_qnx(pack_openigtlink_transform("PhysioNet_ECGSYN", 18.0, 12.0, 6.0, 18.0, 22.0, 0.0)))
            results.append({"name": "Truncated Frame (200ms)", "pass": r4.get("os") == "QNX 8.0", "detail": f"survived (frames={r4.get('frames')})"})
            # 5. Invalid msg type
            bad = struct.pack(">H12s20sIIQQ", 2, b"INVALID_MSG\x00", b"BAD".ljust(20, b"\x00"), 0, 0, 48, 0) + b"\x00" * 48
            raw_qnx(bad)
            r5 = json.loads(raw_qnx(pack_openigtlink_transform("PhysioNet_ECGSYN", 18.0, 12.0, 6.0, 18.0, 22.0, 0.0)))
            results.append({"name": "Invalid IGTL Type", "pass": r5.get("os") == "QNX 8.0", "detail": f"survived (frames={r5.get('frames')})"})
            # 6. Arrhythmia 72->165 BPM
            h = McSharryHeartModel(base_bpm=72.0); h.arrhythmia_active = True
            mc = 999.0
            for _ in range(15):
                c = h.step(0.01)
                rx = json.loads(raw_qnx(pack_openigtlink_transform("PhysioNet_ECGSYN", c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm, 18.0, 22.0, 0.0)))
                mc = min(mc, float(rx.get("clearance_mm", 0.0)))
            results.append({"name": "Arrhythmia (72->165 BPM)", "pass": mc >= 2.0, "detail": f"min_clearance={mc}mm (>=2.0mm)"})
            self._send(200, json.dumps({"passed": sum(1 for r in results if r["pass"]), "total": len(results), "results": results}).encode("utf-8"))
            return
        self._send(404, b'{"error":"not found"}')


def main() -> None:
    port = int(os.environ.get("SURGGATE_UI_PORT", "8790"))
    server = HTTPServer(("127.0.0.1", port), SurgGateHandler)
    print(f"[SurgGate-RT Studio] http://127.0.0.1:{port} | QNX={QNX_ADDR} | Linux={LINUX_ADDR}")
    server.serve_forever()


if __name__ == "__main__":
    main()
