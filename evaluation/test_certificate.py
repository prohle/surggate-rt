"""Negative controls for the offline certificate."""
import csv
import gzip
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from certify_commands import ROOT, Box, S, certify, radius, series, squared_distance, tip


class CertificateTests(unittest.TestCase):
    def test_interior_minimum(self):
        # Straight tip (0,0,6) projects to u = -11.2 on this enlarged segment.
        d = squared_distance((0, 0, 0), -12*S, -10*S)
        self.assertEqual(d.lo, 1156*S//100)  # (3.4 mm)^2
        self.assertEqual(d.lo, d.hi)

    def test_regenerated_cycle(self):
        def volumes(path):
            with path.open() as f:
                return [Fraction(row['v_lv']) for row in csv.DictReader(f)]
        shipped = volumes(ROOT/'cardiac/naghavi.csv')
        repeat = volumes(ROOT/'evidence/commands/regenerated.csv')
        self.assertEqual(len(shipped), 100)
        for a, b in zip(shipped, repeat, strict=True):
            self.assertLess(abs(a-b), Fraction('0.001469'))
            delta = radius(a)-radius(b)
            self.assertLess(max(abs(delta.lo), abs(delta.hi)), S*141//10**6)

    def test_invalid_angle(self):
        with self.assertRaises(ValueError):
            series(Box.of(5), 1)

    def test_corrupted_reply(self):
        with (ROOT/'cardiac/naghavi.csv').open() as f:
            volumes = [Fraction(r['v_lv']) for r in csv.DictReader(f)]
        with gzip.open(ROOT/'evidence/commands/control.jsonl.gz', 'rt') as f:
            rows = [json.loads(next(f)) for _ in range(3)]
        for change, reason in [
                ({'frames': 4}, 'discontinuity'),
                ({'meas_vessel': [0, 0, 0]}, 'phase'),
                ({'safe_joints': [-45, 0, 2],
                  'safe_tip': [v.lo/S for v in tip((-45, 0, 2))]}, 'margin not certified')]:
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as d:
                with gzip.open(Path(d)/'control.jsonl.gz', 'wt') as f:
                    for row in rows[:2]+[dict(rows[2], **change)]:
                        print(json.dumps(row), file=f)
                with self.assertRaisesRegex(ValueError, reason):
                    certify(Path(d), 'control', volumes)


if __name__ == '__main__':
    unittest.main()
