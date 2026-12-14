"""Automated test suite for SurgGate-RT (ECGSYN Aortic Root + OpenIGTLink v2 + Steerable Catheter Plant + Virtual Fixture)."""

from __future__ import annotations

import json
import math
import socket
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cardiac"))

from ai_tavr_planner import UntrustedAITAVRPlanner  # noqa: E402
from catheter_plant import RoboticCatheterPlant, continuum_fk_mm  # noqa: E402
from mcsharry_igtl import McSharryHeartModel, pack_openigtlink_transform  # noqa: E402


class TestSurgGateRT(unittest.TestCase):
    def test_mcsharry_ode_and_hemodynamics(self) -> None:
        heart = McSharryHeartModel(base_bpm=72.0)
        normal = [heart.step(0.01) for _ in range(100)]
        self.assertTrue(all(60.0 <= s.heart_rate_bpm <= 85.0 for s in normal))
        self.assertTrue(any(s.valve_open_frac > 0.3 for s in normal))

        heart.arrhythmia_active = True
        arr = [heart.step(0.01) for _ in range(50)]
        self.assertTrue(any(s.heart_rate_bpm > 120.0 for s in arr))

    def test_openigtlink_v2_binary_frame_and_catheter_plant(self) -> None:
        frame = pack_openigtlink_transform(
            "ECGSYN_LCA_OSTIUM", -11.0, 0.5, 10.2, -34.0, 3.5, 0.5, ts=12.5, balloon_cmd_atm=6.0
        )
        self.assertEqual(len(frame), 106)
        version, msg_type = struct.unpack(">H12s", frame[:14])
        self.assertEqual(version, 2)
        self.assertTrue(msg_type.startswith(b"TRANSFORM"))
        body = struct.unpack(">12f", frame[58:])
        self.assertAlmostEqual(body[0], -34.0, places=4)
        self.assertAlmostEqual(body[5], 6.0, places=4)
        self.assertAlmostEqual(body[9], -11.0, places=4)

        plant = RoboticCatheterPlant()
        # Coaxial expansion over 1.0 s (10 x 0.1 s syringe steps) increases CoCr stent diameter; ESTOP vents balloon
        for _ in range(10):
            s1 = plant.step(0.1, [0.0, 0.0, 6.0], [0.0, 0.0, 6.0], 6.0, 6.0, False, "RUN")
        self.assertEqual(s1["crtk_operating_state"], "ENABLED")
        self.assertGreater(s1["balloon_measured_atm"], 2.0)
        self.assertGreater(s1["stent_diameter_mm"], 10.0)
        s2 = plant.step(0.5, [0.0, 0.0, 6.0], [0.0, 0.0, 6.0], 6.0, 0.0, True, "ESTOP")
        self.assertEqual(s2["crtk_operating_state"], "FAULT_ESTOP")
        self.assertEqual(s2["balloon_measured_atm"], 0.0)

    def test_live_virtual_fixture_and_balloon_interlock(self) -> None:
        q_col = (-34.0, 3.5, 0.5)
        tip_col = continuum_fk_mm(*q_col)
        tested = False
        for port in (18944, 18945):
            try:
                def send(x, y, z, ts, q=q_col, bal=6.0):
                    fr = pack_openigtlink_transform(
                        "ECGSYN_LCA_OSTIUM", x, y, z, q[0], q[1], q[2], ts=ts, balloon_cmd_atm=bal
                    )
                    with socket.create_connection(("127.0.0.1", port), timeout=1.0) as s:
                        s.sendall(fr)
                        return json.loads(s.recv(4096).decode("utf-8"))

                for i in range(6):
                    send(-16.0, 0.0, 12.0, 500.0 + 0.02 * i)
                r = send(tip_col[0], tip_col[1], tip_col[2], 500.12)  # LCA ostium jumps onto catheter tip
                sx, sy, sz = r["safe_tip"]
                self.assertEqual(r["deflected"], 1)
                self.assertGreaterEqual(math.dist((sx, sy, sz), tip_col), 5.99)
                self.assertGreaterEqual(r["clearance_mm"], 1.99)
                self.assertEqual(r["breach"], 0)
                self.assertEqual(r["balloon_inhibited"], 1)
                self.assertEqual(r["balloon_safe_atm"], 0.0)

                # Coaxial inside aortic annulus (0, 0, 0): 6.0 atm balloon deployment permitted
                r_coax = send(-11.0, 0.0, 10.0, 500.16, q=(0.0, 0.0, 6.0), bal=6.0)
                self.assertEqual(r_coax["balloon_inhibited"], 0)
                self.assertAlmostEqual(r_coax["balloon_safe_atm"], 6.0, places=2)
                tested = True
            except OSError:
                continue

        if not tested:
            self.skipTest("No live controller reachable")

    def test_untrusted_ai_tavr_planner_simplex_modes(self) -> None:
        planner = UntrustedAITAVRPlanner()
        for _ in range(6):
            p_nom = planner.step(-11.0, 0.2, 10.0, valve_open_frac=0.4)
        self.assertEqual(p_nom.mode, "AI_COAXIAL_TRACKING")
        self.assertGreater(p_nom.contrast_snr, 0.85)
        self.assertLess(abs(p_nom.pitch_deg), 2.0)
        self.assertAlmostEqual(p_nom.insert_mm, 6.0, places=1)

        planner.hallucination_active = True
        planner.auto_deploy_requested = True
        for _ in range(8):
            p_hal = planner.step(-11.0, 0.2, 10.0, valve_open_frac=0.4)
        self.assertEqual(p_hal.mode, "AI_CONTRAST_DROPOUT_DRIFT")
        self.assertLess(p_hal.contrast_snr, 0.25)
        self.assertGreater(p_hal.lcc_calcium_attention, 0.85)
        self.assertLess(p_hal.pitch_deg, -28.0)
        self.assertEqual(p_hal.balloon_proposal_atm, 6.0)


if __name__ == "__main__":
    unittest.main()
