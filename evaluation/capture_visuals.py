"""Capture README visuals from the running Studio with headless Chrome (per-shot timeout).

static : evidence-driven pages (prediction/timing, fault recovery)
live   : sets the scenario (collision + tachycardia), kills the QNX controller through the UI API,
         lets it recover, then captures the main workstation at 1600x900.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = "http://127.0.0.1:8790"
OUT = ROOT / "docs" / "media"

SHOTS = {
    "static": [
        ("03_prediction_and_timing.png", 1600, 900, "/visuals/prediction_and_timing.html", 3000),
        ("04_fault_recovery.png", 1600, 620, "/visuals/fault_recovery.html", 3000),
    ],
    "live": [
        ("02_fixture_before_after.png", 1600, 840, "/heart.html?embed=1&hold_intrusion=1", 4500),
        ("05_live_workstation.png", 1600, 900, "/?hold_intrusion=1", 4500),
    ],
    "deployed": [
        ("06_coaxial_valve_deployed.png", 1600, 840, "/heart.html?embed=1&hold_deployed=1", 3500),
    ],
}


def call(path, body=None, method="GET"):
    data = json.dumps(body or {}).encode() if method == "POST" else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=8).read())


def shot(name, w, h, path, vt):
    dest = OUT / name
    if dest.exists():
        dest.unlink()
    try:
        subprocess.run([CHROME, "--headless=new", "--enable-webgl", "--ignore-gpu-blocklist", "--hide-scrollbars", f"--window-size={w},{h}",
                        f"--virtual-time-budget={vt}", f"--screenshot={dest}", BASE + path],
                       timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("TIMEOUT", name)
    print(name, dest.exists() and dest.stat().st_size)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "static"
    if which == "live":
        call("/api/collision", {"on": True}, "POST")
        call("/api/balloon", {"atm": 6.0, "reset_valve": True}, "POST")
        if not call("/api/tick")["cardiac"]["arrhythmia"]:
            call("/api/arrhythmia", method="POST")
        else:
            call("/api/kpi_reset", method="POST")
        for _ in range(60):  # accumulate KPI frames for this scenario
            call("/api/tick")
            time.sleep(0.05)
        print("kill:", call("/api/kill", method="POST"))
        for _ in range(40):  # keep a client streaming so the controller sees its first valid frame
            call("/api/tick")
            time.sleep(0.05)
        print("fault:", call("/api/qnx_status")["fault"])
    elif which == "deployed":
        call("/api/collision", {"on": False}, "POST")
        call("/api/balloon", {"atm": 6.0, "reset_valve": True}, "POST")
        for _ in range(75):  # ramp syringe pump to 6.0 atm & expand 24 mm CoCr stent frame coaxially
            call("/api/tick")
            time.sleep(0.02)
    for s in SHOTS[which]:
        shot(*s)
