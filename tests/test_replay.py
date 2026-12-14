"""Independent interval certificate for the stored samples and interpolation."""
from fractions import Fraction
from pathlib import Path
import csv
import math
import sys
import unittest

CARD = Path(__file__).resolve().parents[1] / "cardiac"
sys.path.insert(0, str(CARD))
from replay import Replay, BEAT, position


class ReplayTests(unittest.TestCase):
    def test_displacement_certificate(self):
        with (CARD / "naghavi.csv").open() as f:
            volumes = [Fraction(r["v_lv"]) for r in csv.DictReader(f)]
        self.assertEqual(len(volumes), 100)
        self.assertTrue(all(50 < v < 102 for v in volumes))
        # Exact rational bounds for the radicand. Float only proposes the bin.
        def radius_bin(v):
            k = math.floor(100000*(750*float(v)/math.pi)**(1/3))
            self.assertLessEqual(Fraction(k,100000)**3 * Fraction("3.141592653590"),750*v)
            self.assertGreaterEqual(Fraction(k+1,100000)**3 * Fraction("3.141592653589"),750*v)
            return k

        # Bound radius in every 0.1 ms subinterval by its two endpoint bins.
        bins = [radius_bin((v*(100-j)+volumes[(i+1)%100]*j)/100)
                for i,v in enumerate(volumes) for j in range(100)]
        cyclic = bins + bins[:601]
        worst = 0
        for i,k in enumerate(bins):
            window = cyclic[i:i+602]
            worst = max(worst,max(window)-min(window)+1)
        self.assertLess(worst, 363000-10, worst)
        print("Continuous 60 ms displacement upper bound (mm)", worst/100000)

    def test_wrap_and_rate(self):
        h = Replay()
        for speed in (1,2):
            h.arrhythmia_active = speed==2
            for i in range(1,101):
                c = h.step(.01)
                v,p,a,_ = BEAT[(speed*i)%100]
                self.assertAlmostEqual(c.lv_volume_ml,v)
                self.assertAlmostEqual(c.lv_pressure_mmhg,p)
                self.assertAlmostEqual(c.ao_pressure_mmhg,a)
                self.assertLess(math.dist(position(v),(c.vessel_x_mm,c.vessel_y_mm,c.vessel_z_mm)),1e-8)

    def test_version_and_target_gate(self):
        from unittest.mock import patch
        sys.path.insert(0,str(CARD.parent/"studio"))
        import server
        for packet in ({"os":"Linux","model":"cycle-template-v2"},{"os":"QNX 8.0","model":"old"}):
            with patch.object(server,"EXPECTED","QNX 8.0"), patch.object(server,"_send_igtl",return_value=packet):
                self.assertIn("error",server.advance()["qnx"])
                self.assertEqual(server.LAST_ACTUATOR["state"],"ESTOP")
