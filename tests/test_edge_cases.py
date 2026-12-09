"""Full Edge-Case Suite against live QNX 8.0 SurgGate-RT (:18944)."""

from __future__ import annotations

import json
import math
import socket
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402

PORT = 18944


def send_raw(data: bytes) -> str:
    with socket.create_connection(("127.0.0.1", PORT), timeout=1.5) as s:
        s.sendall(data)
        s.shutdown(socket.SHUT_WR)
        return s.recv(1024).decode("utf-8", errors="replace").strip()


def main() -> int:
    passed = 0
    total = 6

    # 1. NaN input guard
    r1 = json.loads(send_raw(pack_openigtlink_transform("PhysioNet_ECGSYN", float("nan"), 12.0, 6.0, 18.0, 22.0, 0.0)))
    ok1 = r1.get("error") == "non_finite_input" and r1.get("estop") == 1
    print(f"  [{'PASS' if ok1 else 'FAIL'}] 1. NaN input guard          -> {r1}")
    passed += int(ok1)

    # 2. Inf input guard
    r2 = json.loads(send_raw(pack_openigtlink_transform("PhysioNet_ECGSYN", float("inf"), 12.0, 6.0, 18.0, 22.0, 0.0)))
    ok2 = r2.get("error") == "non_finite_input" and r2.get("estop") == 1
    print(f"  [{'PASS' if ok2 else 'FAIL'}] 2. Inf input guard          -> {r2}")
    passed += int(ok2)

    # 3. Singularity (dist == 0.0 mm) deterministic +Z retraction
    r3 = json.loads(send_raw(pack_openigtlink_transform("PhysioNet_ECGSYN", 27.84, 14.56, 6.0, 18.0, 22.0, 0.0)))
    ok3 = r3.get("deflected") == 1 and r3.get("clearance_mm", 0) >= 2.0 and all(math.isfinite(x) for x in r3.get("safe_tip", []))
    print(f"  [{'PASS' if ok3 else 'FAIL'}] 3. dist==0 singularity      -> deflected={r3.get('deflected')} clearance={r3.get('clearance_mm')}mm")
    passed += int(ok3)

    # 4. Truncated OpenIGTLink frame (<106 bytes) must not crash server
    send_raw(b"\x00\x02TRANSFORM" + b"\x00" * 10)
    r4 = json.loads(send_raw(pack_openigtlink_transform("PhysioNet_ECGSYN", 18.0, 12.0, 6.0, 18.0, 22.0, 0.0)))
    ok4 = r4.get("os") == "QNX 8.0"
    print(f"  [{'PASS' if ok4 else 'FAIL'}] 4. Truncated frame survival -> server alive (frames={r4.get('frames')})")
    passed += int(ok4)

    # 5. Wrong OpenIGTLink message type must not crash server
    bad_hdr = struct.pack(">H12s20sIIQQ", 2, b"INVALID_MSG\x00", b"BAD".ljust(20, b"\x00"), 0, 0, 48, 0) + b"\x00" * 48
    send_raw(bad_hdr)
    r5 = json.loads(send_raw(pack_openigtlink_transform("PhysioNet_ECGSYN", 18.0, 12.0, 6.0, 18.0, 22.0, 0.0)))
    ok5 = r5.get("os") == "QNX 8.0"
    print(f"  [{'PASS' if ok5 else 'FAIL'}] 5. Invalid msg type survival-> server alive (frames={r5.get('frames')})")
    passed += int(ok5)

    # 6. Sudden Arrhythmia (72 -> 165 BPM) + boundary oscillation
    heart = McSharryHeartModel(base_bpm=72.0)
    heart.arrhythmia_active = True
    min_clr = 999.0
    for _ in range(30):
        c = heart.step(0.01)
        r = json.loads(send_raw(pack_openigtlink_transform("PhysioNet_ECGSYN", c.vessel_x_mm, c.vessel_y_mm, c.vessel_z_mm, 18.0, 22.0, 0.0)))
        min_clr = min(min_clr, float(r.get("clearance_mm", 0.0)))
    ok6 = min_clr >= 2.0
    print(f"  [{'PASS' if ok6 else 'FAIL'}] 6. Arrhythmia oscillation   -> min_clearance={min_clr}mm (>= 2.0mm)")
    passed += int(ok6)

    print(f"\n[QNX 8.0 Edge-Case Suite] {passed}/{total} PASSED")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
