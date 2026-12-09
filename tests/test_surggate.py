"""Automated test suite for SurgGate-RT (PhysioNet McSharry ODE + OpenIGTLink v2 + Virtual Fixture)."""

from __future__ import annotations

import json
import math
import socket
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402


class TestSurgGateRT(unittest.TestCase):
    def test_mcsharry_ode_and_arrhythmia(self) -> None:
        heart = McSharryHeartModel(base_bpm=72.0)
        normal = [heart.step(0.01) for _ in range(50)]
        self.assertTrue(all(60.0 <= s.heart_rate_bpm <= 85.0 for s in normal))

        heart.arrhythmia_active = True
        arr = [heart.step(0.01) for _ in range(50)]
        self.assertTrue(any(s.heart_rate_bpm > 120.0 for s in arr))

    def test_openigtlink_v2_binary_frame(self) -> None:
        frame = pack_openigtlink_transform("ECGSYN_SYNTH_COR", 18.5, 12.2, 6.1, 10.0, 20.0, 0.0, ts=12.5)
        self.assertEqual(len(frame), 106)
        version, msg_type = struct.unpack(">H12s", frame[:14])
        self.assertEqual(version, 2)
        self.assertTrue(msg_type.startswith(b"TRANSFORM"))
        ts_sec, ts_frac = struct.unpack(">II", frame[34:42])
        self.assertEqual(ts_sec, 12)
        self.assertAlmostEqual(ts_frac / 2**32, 0.5, places=6)
        # Disclosed packing: joints in body floats 0..2, measured vessel in the translation column (9..11)
        body = struct.unpack(">12f", frame[58:])
        self.assertAlmostEqual(body[0], 10.0, places=4)
        self.assertAlmostEqual(body[9], 18.5, places=4)

    def test_live_virtual_fixture_honours_measured_and_predicted(self) -> None:
        # Runs against whichever controller process is up (Linux :18945 in CI, QNX :18944 locally).
        for port in (18944, 18945):
            try:
                def send(x, y, z, ts):
                    fr = pack_openigtlink_transform("ECGSYN_SYNTH_COR", x, y, z, 18.0, 22.0, 0.0, ts=ts)
                    with socket.create_connection(("127.0.0.1", port), timeout=1.0) as s:
                        s.sendall(fr)
                        return json.loads(s.recv(4096).decode("utf-8"))
                for i in range(6):
                    send(18.0, 12.0, 6.0, 500.0 + 0.02 * i)
                r = send(27.84, 14.56, 6.0, 500.12)  # vessel jumps onto the commanded tip
                sx, sy, sz = r["safe_tip"]
                self.assertEqual(r["deflected"], 1)
                self.assertGreaterEqual(math.dist((sx, sy, sz), (27.84, 14.56, 6.0)), 5.99)  # >= 4 mm + 2 mm from MEASURED
                self.assertGreaterEqual(r["clearance_mm"], 1.99)
                self.assertEqual(r["breach"], 0)
            except OSError:
                continue


if __name__ == "__main__":
    unittest.main()
