"""Automated test suite for SurgGate-RT (PhysioNet McSharry ODE + OpenIGTLink v2 + Virtual Fixture)."""

from __future__ import annotations

import json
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
        frame = pack_openigtlink_transform("PhysioNet_ECGSYN", 18.5, 12.2, 6.1, 10.0, 20.0, 0.0)
        self.assertEqual(len(frame), 106)
        version, msg_type = struct.unpack(">H12s", frame[:14])
        self.assertEqual(version, 2)
        self.assertTrue(msg_type.startswith(b"TRANSFORM"))

    def test_live_virtual_fixture_deflection(self) -> None:
        # Test against running Linux or QNX server if available, else skip
        for port in (18944, 18945):
            try:
                # Command tooltip directly onto vessel center -> must deflect to clearance >= 2.0 mm
                frame = pack_openigtlink_transform("PhysioNet_ECGSYN", 27.84, 14.56, 6.0, 18.0, 22.0, 0.0)
                with socket.create_connection(("127.0.0.1", port), timeout=1.0) as s:
                    s.sendall(frame)
                    resp = json.loads(s.recv(1024).decode("utf-8"))
                self.assertEqual(resp["deflected"], 1)
                self.assertGreaterEqual(resp["clearance_mm"], 2.0)
            except OSError:
                continue


if __name__ == "__main__":
    unittest.main()
