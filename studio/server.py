"""SurgGate-RT Studio Server — Streams simulated TAVR policy and ModularCirc replay over private frames to QNX 8.0."""

from __future__ import annotations

import copy
import threading
import time
from collections import deque
import json
import math
import os
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

CARDIAC_DIR = Path(__file__).resolve().parent.parent / "cardiac"
sys.path.insert(0, str(CARDIAC_DIR))

from ai_tavr_planner import UntrustedAITAVRPlanner  # noqa: E402
from catheter_plant import RoboticCatheterPlant, continuum_fk_mm  # noqa: E402
from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402

EXPECTED = os.getenv("SURGGATE_EXPECT", "QNX 8.0")
if EXPECTED not in ("Windows","Linux","QNX 8.0"):
    raise ValueError(EXPECTED)
STUDIO_DIR = Path(__file__).resolve().parent
QNX_ADDR = ("127.0.0.1", int(os.environ.get("SURGGATE_QNX_PORT", "18944")))
LINUX_ADDR = ("127.0.0.1", int(os.environ.get("SURGGATE_LINUX_PORT", "18945")))

from replay import Replay

HEART = Replay()
PLANT = RoboticCatheterPlant(tau_servo_s=0.030)
AI_PLANNER = UntrustedAITAVRPlanner()
SAFE_POSE = {"q1": 0.0, "q2": 0.0, "q3": 6.0}           # coaxial inside Native Aortic Valve Annulus (0,0,0)
COLLISION_POSE = {"q1": -34.0, "q2": 3.5, "q3": 0.5}    # steerable flex-sheath deflected into Left Coronary Ostium
JOINTS = dict(SAFE_POSE)
MANUAL_OVERRIDE = {"active": False}
BALLOON = {"cmd_atm": 0.0}
LAST_ACTUATOR = {"state": "ESTOP"}
SUP_ADDR = ("127.0.0.1", int(os.environ.get("SURGGATE_SUP_PORT", "18950")))
KPI: dict = {}


def _kpi_reset() -> None:
    KPI.update(n=0, on_min=float("inf"), off_min=float("inf"), inside_on=0, inside_off=0)


_kpi_reset()


def _kpi_snapshot() -> dict:
    f = lambda v: None if v == float("inf") else round(v, 2)  # noqa: E731
    return {
        "frames": KPI["n"],
        "min_true_clearance_on_mm": f(KPI["on_min"]),
        "min_true_clearance_off_mm": f(KPI["off_min"]),
        "frames_inside_on": KPI["inside_on"],
        "frames_inside_off": KPI["inside_off"],
    }


def _recv_line(s: socket.socket, limit: int = 65536) -> str:
    chunks: list[bytes] = []
    total = 0
    while total < limit:
        chunk = s.recv(4096)
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if b"\n" in chunk:
            break
    return b"".join(chunks).decode("utf-8", errors="replace").strip()


def _supervisor(cmd: str) -> dict:
    try:
        with socket.create_connection(SUP_ADDR, timeout=1.5) as s:
            s.sendall((cmd + "\n").encode())
            return json.loads(_recv_line(s))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "lines": [], "fault": None, "actuator": "UNREACHABLE"}


RESULTS_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "results"


def _load_benchmarks() -> dict:
    """Aggregate stored loaded-periodic benchmark artifacts (benchmarks/results/*.json). Nothing is hard-coded."""
    runs: dict[str, list[dict]] = {}
    for p in sorted(RESULTS_DIR.glob("*.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if "config" in r:
            runs.setdefault(r["config"], []).append(r)
    out = []
    for cfg, rs in runs.items():
        def agg(key: str) -> dict:
            vals = sorted(float(x[key]) for x in rs)
            return {"min": round(vals[0], 1), "median": round(vals[len(vals) // 2], 1), "max": round(vals[-1], 1)}
        out.append({
            "config": cfg,
            "os": rs[0].get("os"),
            "sched": rs[0].get("sched"),
            "sched_applied": all(x.get("sched_applied") for x in rs),
            "environment": rs[0].get("environment"),
            "runs": len(rs),
            "samples_per_run": rs[0].get("samples"),
            "cpu_hogs": rs[0].get("cpu_hogs"),
            "p50_us": agg("p50_jitter_us"),
            "p99_us": agg("p99_jitter_us"),
            "max_us": agg("max_jitter_us"),
            "deadline_misses_2ms": sum(int(x.get("deadline_misses_2ms", 0)) for x in rs),
        })
    return {"configs": out, "source_dir": "benchmarks/results"}


def _kpis() -> dict:
    b = _load_benchmarks()["configs"]
    pick = lambda name: next((c for c in b if c["config"] == name), None)  # noqa: E731
    q, l = pick("qnx_sched_fifo_qemu"), pick("linux_default_wsl")
    row = lambda c: None if not c else {  # noqa: E731
        "p99_median_us": c["p99_us"]["median"],
        "max_us": c["max_us"]["max"],
        "runs": c["runs"],
        "samples": c["samples_per_run"],
        "hogs": c["cpu_hogs"],
    }
    return {"jitter": {"qnx_fifo_qemu": row(q), "linux_default_wsl": row(l)}}


QNX_LATS = deque(maxlen=200)


_stream_socket = None


def _disconnect():
    global _stream_socket
    if _stream_socket is not None:
        _stream_socket.close()
        _stream_socket = None


def _send_igtl(addr: tuple[str, int], frame: bytes) -> dict:
    global _stream_socket
    try:
        if _stream_socket is None:
            _stream_socket = socket.create_connection(addr, timeout=0.12)
            _stream_socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        _stream_socket.sendall(frame)
        return json.loads(_recv_line(_stream_socket))
    except Exception as exc:
        _disconnect()  # Never retry a stale frame. Reconnect on the next release.
        return {"error": str(exc), "latency_us": 0.0, "clearance_mm": 0.0, "deflected": 0, "breaches": 0}


def _stats(vals) -> dict:
    if not vals:
        return {"p50": 0.0, "p99": 0.0, "max": 0.0, "n": 0}
    s = sorted(list(vals)[-200:])
    return {
        "p50": round(s[len(s) // 2], 2),
        "p99": round(s[min(len(s) - 1, int(len(s) * 0.99))], 2),
        "max": round(s[-1], 2),
        "n": len(s),
    }


lock = threading.Lock()
latest = None
paused = False
recovery = []


def advance():
    c = HEART.step(dt=0.01)
    ai_prop = AI_PLANNER.step(c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm, c.valve_open_frac)
    if not MANUAL_OVERRIDE["active"]:
        JOINTS["q1"] = ai_prop.pitch_deg
        JOINTS["q2"] = ai_prop.yaw_deg
        JOINTS["q3"] = ai_prop.insert_mm
    b_atm = BALLOON["cmd_atm"]
    frame = pack_openigtlink_transform(
        f"SG_NAGHAVI:{round(HEART.phase*100)%100:02d}" if os.getenv("QNX_LIVE") == "1" else "SG_NAGHAVI",
        c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm,
        JOINTS["q1"], JOINTS["q2"], JOINTS["q3"], ts=c.t_sec, balloon_cmd_atm=b_atm,
    )
    start = time.perf_counter_ns()
    qnx_res = _send_igtl(QNX_ADDR, frame)
    rtt = (time.perf_counter_ns()-start)/1e6
    if "error" not in qnx_res and qnx_res.get("model") != "cycle-template-v2":
        qnx_res = {"error":"Incomplete telemetry"}
    if "error" not in qnx_res and qnx_res.get("os") != EXPECTED:
        qnx_res = {"error": "Expected " + EXPECTED + ", received " + str(qnx_res.get("os"))}
    # Derive both views from one transaction. No fixture-off packet on the live path.
    qnx_off = dict(qnx_res, safe_tip=qnx_res.get("tip"), safe_joints=qnx_res.get("cmd_joints"),
                   clearance_mm=qnx_res.get("clearance_cmd_mm"), fixture=0, deflected=0)
    cmd_j = [JOINTS["q1"], JOINTS["q2"], JOINTS["q3"]]
    if "error" not in qnx_res:
        LAST_ACTUATOR["state"] = qnx_res.get("actuator", "ESTOP")
        QNX_LATS.append(float(qnx_res.get("latency_us", 0.0)))
        fut = copy.deepcopy(HEART).step(dt=0.03)
        fv = (fut.vessel_x_mm, fut.vessel_y_mm, fut.vessel_z_mm)
        on = math.dist(qnx_res["safe_tip"], fv) - 4.0
        off = math.dist(qnx_res["tip"], fv) - 4.0
        if LAST_ACTUATOR["state"] == "RUN":
            KPI["n"] += 1
            KPI["on_min"] = min(KPI["on_min"], on)
            KPI["off_min"] = min(KPI["off_min"], off)
            KPI["inside_on"] += int(on < 0)
            KPI["inside_off"] += int(off < 0)
        plant_state = PLANT.step(
            0.01, cmd_j, qnx_res.get("safe_joints", cmd_j),
            b_atm, float(qnx_res.get("balloon_safe_atm", 0.0)),
            bool(qnx_res.get("balloon_inhibited", 0)), LAST_ACTUATOR["state"],
        )
    else:
        LAST_ACTUATOR["state"] = "ESTOP"
        plant_state = PLANT.step(0.01, cmd_j, PLANT.measured_js, b_atm, 0.0, True, "ESTOP")
    payload = {
        "cardiac": c.__dict__,
        "round_trip_ms": round(rtt,3),
        "ai_planner": ai_prop.__dict__,
        "joints": dict(JOINTS),
        "collision": AI_PLANNER.hallucination_active,
        "balloon_cmd_atm": b_atm,
        "plant": plant_state,
        "qnx": qnx_res,
        "qnx_fixture_off": qnx_off,
        "qnx_stats": _stats(QNX_LATS),
        "kpi": _kpi_snapshot(),
    }
    return payload


def stream():
    """One producer. Skip missed wall releases rather than bursting stale commands."""
    global latest
    due = time.monotonic()
    skipped = 0
    while True:
        time.sleep(max(0., due-time.monotonic()))
        try:
            with lock:
                late = time.monotonic()-due
                if paused:
                    payload = {"qnx": {"error": "Stream paused"}}
                else:
                    payload = advance()
                    state = payload["qnx"].get("actuator")
                    if not state or (state == "ESTOP" and recovery and recovery[-1] == "RUN"):
                        recovery.clear()
                    if len(recovery) < 3 and state:
                        recovery.append(state)
                policy = payload["qnx"].get("policy")
                payload.update(paused=paused, recovery=recovery, target=EXPECTED,
                               capsule=policy=="capsule-v1",
                               allowance_mm={"sphere-v1":5.70, "replay-v1":3.63}.get(policy))
                payload.update(skipped=skipped, release_late_ms=round(late*1000,3))
                latest = time.monotonic(), json.dumps(payload, allow_nan=False).encode()
        except Exception as exc:
            latest = time.monotonic(), json.dumps({"qnx":{"error":str(exc)}}).encode()
        due += .01
        behind = max(0, math.ceil((time.monotonic()-due)/.01))
        skipped += behind
        due += behind*.01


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
        if path in ("/lab", "/", "/index.html"):
            self._send(200, (STUDIO_DIR / "lab.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/challenge":
            self._send(200, (STUDIO_DIR.parent/"docs/hold-lab.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/anatomy":
            self._send(200, (STUDIO_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/advanced.html":
            self._send(200, (STUDIO_DIR / "advanced.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/api/qnx_status":
            st = _supervisor("STATUS") if EXPECTED == "QNX 8.0" else {"error":"No supervisor"}
            self._send(200, json.dumps(st).encode("utf-8"))
            return
        if path == "/api/kpis":
            self._send(200, json.dumps(_kpis()).encode("utf-8"))
            return
        if path == "/heart.html":
            self._send(200, (STUDIO_DIR / "heart.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/tavr_scene.html":
            self._send(200, (STUDIO_DIR / "tavr_scene.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/fixture_scene.html":
            self._send(200, (STUDIO_DIR / "fixture_scene.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/api/benchmarks":
            self._send(200, json.dumps(_load_benchmarks()).encode("utf-8"))
            return
        if path == "/api/benchmark_runs":
            runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RESULTS_DIR.glob("*.json"))]
            self._send(200, json.dumps(runs).encode("utf-8"))
            return
        if path.startswith("/evidence/") or path.startswith("/visuals/"):
            base = (STUDIO_DIR.parent / "evidence") if path.startswith("/evidence/") else (STUDIO_DIR.parent / "docs" / "visuals")
            f = base / Path(path).name
            if f.is_file():
                ct = "application/json" if f.suffix == ".json" else ("image/svg+xml" if f.suffix == ".svg" else "text/html; charset=utf-8")
                self._send(200, f.read_bytes(), ct)
                return
        if path == "/api/tick":
            cached = latest
            age = (time.monotonic()-cached[0])*1000 if cached else float("inf")
            if age > 50:
                self._send(503, b'{"qnx":{"error":"No fresh sample"}}')
            else:
                payload = json.loads(cached[1])
                payload['cache_age_ms'] = round(age, 1)
                self._send(200, json.dumps(payload).encode())
            return
        self._send(404, b'{"error":"not found"}')

    def do_POST(self) -> None:
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self._send(415, b'{"error":"Send JSON"}')
            return
        with lock:
            self.handle_command()

    def handle_command(self):
        global paused
        path = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        if path == "/api/stream":
            was_paused = paused
            paused = bool(body["paused"])
            # Closing on injection can cause DISCONNECT before the loop stalls.
            # Keep the session silent until resume, then drop the old socket.
            live = os.getenv("QNX_LIVE") == "1"
            if (live and was_paused and not paused) or (not live and paused):
                _disconnect()
            recovery.clear()
            self._send(200, json.dumps({"paused": paused}).encode())
            return
        if path == "/api/fault":
            fault = body.get("mode")
            if EXPECTED != "QNX 8.0" or fault not in ("FREEZE", "STALL", "KILL"):
                self._send(409, b'{"error":"QNX fault unavailable"}')
                return
            before = _supervisor("STATUS")
            if paused or before.get("actuator") != "RUN":
                self._send(409, b'{"error":"Requires RUN"}')
                return
            result = _supervisor(fault)
            if result.get("ok"):
                if os.getenv("QNX_LIVE") != "1":
                    _disconnect()
                paused = True
                recovery.clear()
            result["old_pid"] = before["pid"]
            self._send(200 if result.get("ok") else 503, json.dumps(result).encode())
            return
        if path == "/api/arrhythmia":
            HEART.arrhythmia_active = not HEART.arrhythmia_active
            _kpi_reset()
            self._send(200, json.dumps({"arrhythmia": HEART.arrhythmia_active}).encode("utf-8"))
            return
        if path == "/api/collision":
            on = bool(body.get("on", True))
            MANUAL_OVERRIDE["active"] = False
            AI_PLANNER.hallucination_active = on
            JOINTS.update(COLLISION_POSE if on else SAFE_POSE)
            AI_PLANNER._state_q = [JOINTS["q1"], JOINTS["q2"], JOINTS["q3"]]
            _kpi_reset()
            self._send(200, json.dumps({"collision": on, "ai_mode": AI_PLANNER.hallucination_active, "joints": JOINTS}).encode("utf-8"))
            return
        if path == "/api/balloon":
            if body.get("reset_valve"):
                PLANT.reset_valve()
            if "atm" in body:
                BALLOON["cmd_atm"] = max(0.0, min(6.0, float(body["atm"])))
            else:
                BALLOON["cmd_atm"] = 0.0 if BALLOON["cmd_atm"] > 0.5 else 6.0
            AI_PLANNER.auto_deploy_requested = BALLOON["cmd_atm"] > 0.5
            self._send(200, json.dumps({"balloon_cmd_atm": BALLOON["cmd_atm"], "stent_deployed_frac": PLANT.stent_deployed_frac}).encode("utf-8"))
            return
        if EXPECTED != "QNX 8.0" and path in ("/api/kill","/api/freeze","/api/edge_cases"):
            self._send(409,b'{"error":"QNX supervisor required"}')
            return
        if path == "/api/kill":
            LAST_ACTUATOR["state"] = "ESTOP"
            self._send(200, json.dumps(_supervisor("KILL")).encode("utf-8"))
            return
        if path == "/api/freeze":
            LAST_ACTUATOR["state"] = "ESTOP"
            self._send(200, json.dumps(_supervisor("FREEZE")).encode("utf-8"))
            return
        if path == "/api/kpi_reset":
            _kpi_reset()
            self._send(200, b'{"ok":true}')
            return
        if path == "/api/joints":
            MANUAL_OVERRIDE["active"] = True
            for k in ("q1", "q2", "q3"):
                if k in body:
                    JOINTS[k] = float(body[k])
            self._send(200, json.dumps(JOINTS).encode("utf-8"))
            return
        if path == "/api/edge_cases":
            _disconnect()
            import struct
            def raw_qnx(data: bytes) -> str:
                with socket.create_connection(QNX_ADDR, timeout=1.5) as s:
                    s.sendall(data)
                    return _recv_line(s)
            q_col = (-34.0, 3.5, 0.5)
            tip_col = continuum_fk_mm(*q_col)
            results = []
            r1 = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", float("nan"), 0.0, 10.0, *q_col)))
            results.append({"name": "NaN Input Guard + ESTOP", "pass": r1.get("estop") == 1 and r1.get("actuator") == "ESTOP", "detail": f"error={r1.get('error')} actuator={r1.get('actuator')}"})
            r2 = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", float("inf"), 0.0, 10.0, *q_col)))
            results.append({"name": "Inf Input Guard + ESTOP", "pass": r2.get("estop") == 1 and r2.get("actuator") == "ESTOP", "detail": f"error={r2.get('error')} actuator={r2.get('actuator')}"})
            r3 = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", tip_col[0], tip_col[1], tip_col[2], *q_col)))
            results.append({"name": "dist==0 Singularity", "pass": r3.get("deflected") == 1 and r3.get("clearance_mm", 0) >= 1.99, "detail": f"clearance={r3.get('clearance_mm')}mm (+Z retract)"})
            raw_qnx(b"\x00\x02TRANSFORM" + b"\x00" * 10)
            r4 = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", -11.0, 0.0, 10.0, *q_col)))
            results.append({"name": "Truncated Frame Survival", "pass": r4.get("os") == "QNX 8.0", "detail": f"survived (frames={r4.get('frames')})"})
            bad = struct.pack(">H12s20sIIQQ", 2, b"INVALID_MSG\x00", b"BAD".ljust(20, b"\x00"), 0, 0, 48, 0) + b"\x00" * 48
            raw_qnx(bad)
            for _ in range(2):
                raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM",-11.,0.,10.,*q_col))
            r5 = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", -11.0, 0.0, 10.0, *q_col)))
            results.append({"name": "Invalid IGTL Type + 3f Re-Arm", "pass": r5.get("os") == "QNX 8.0" and r5.get("actuator") == "RUN", "detail": f"actuator={r5.get('actuator')} frames={r5.get('frames')}"})
            h = McSharryHeartModel(base_bpm=72.0); h.arrhythmia_active = True
            mc = 999.0
            for _ in range(15):
                c = h.step(0.01)
                rx = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm, *q_col, ts=100.0 + c.t_sec)))
                mc = min(mc, float(rx.get("clearance_mm", 0.0)))
            results.append({"name": "Arrhythmia (72->165 BPM)", "pass": mc >= 1.99, "detail": f"min_clearance={mc}mm (>=2.0mm)"})
            for i in range(6):
                raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", -16.0, 0.0, 12.0, *q_col, ts=200.0 + 0.02 * i))
            rj = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", tip_col[0], tip_col[1], tip_col[2], *q_col, ts=200.12)))
            sx, sy, sz = rj.get("safe_tip", [0, 0, 0])
            d_meas = math.dist((sx, sy, sz), tip_col)
            results.append({"name": "Ostium Jump (measured binds)", "pass": rj.get("deflected") == 1 and d_meas >= 5.99 and rj.get("clearance_mm", 0) >= 1.99, "detail": f"binding={rj.get('binding')} dist_to_measured={d_meas:.2f}mm"})
            rb_blk = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", tip_col[0], tip_col[1], tip_col[2], *q_col, ts=210.0, balloon_cmd_atm=6.0)))
            for i in range(1,4):
                raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM",-11.,0.,10.,0.,0.,6.,ts=210.+.01*i))
            rb_ok = json.loads(raw_qnx(pack_openigtlink_transform("ECGSYN_LCA_OSTIUM", -11.0, 0.0, 10.0, 0.0, 0.0, 6.0, ts=210.04, balloon_cmd_atm=6.0)))
            results.append({"name": "Balloon Deployment Interlock", "pass": rb_blk.get("balloon_inhibited") == 1 and rb_blk.get("balloon_safe_atm") == 0.0 and rb_ok.get("balloon_inhibited") == 0 and rb_ok.get("balloon_safe_atm") == 6.0, "detail": f"off_axis={rb_blk.get('balloon_safe_atm')}atm coaxial={rb_ok.get('balloon_safe_atm')}atm"})
            self._send(200, json.dumps({"passed": sum(1 for r in results if r["pass"]), "total": len(results), "results": results}).encode("utf-8"))
            return
        self._send(404, b'{"error":"not found"}')


def main() -> None:
    port = int(os.environ.get("SURGGATE_UI_PORT", "8790"))
    server = ThreadingHTTPServer(("127.0.0.1", port), SurgGateHandler)
    print(f"[SurgGate-RT Studio] http://127.0.0.1:{port} | QNX={QNX_ADDR} | Linux={LINUX_ADDR}")
    threading.Thread(target=stream, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
