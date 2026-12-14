"""Rebuild comparison, check cross-run consistency and exercise evidence mutations."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from compare import ROOT, report, sha

BASE=ROOT/'evidence/compare'


class Comparison(unittest.TestCase):
    def test_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name in ('controller.c','supervisor.c'):
                shutil.copy(ROOT/'qnx/lease'/name,dest)
            subprocess.run(['patch','-s','--fuzz=0','-p0','-d',dest],
                           input=(ROOT/'qnx/compare/rules.patch').read_bytes(),check=True)
            subprocess.run([sys.executable,ROOT/'qnx/lease/fixture.py',dest],check=True)
            for run in ('first','second'):
                folder = BASE/run
                self.assertEqual(report(folder),json.loads((folder/'report.json').read_text()))
                hashes = dict(row.split()[::-1] for row in (folder/'inputs.txt').read_text().splitlines())
                for name in ('controller.c','supervisor.c','data.h'):
                    self.assertEqual(sha(dest/name),hashes[name])
                self.assertEqual(sha(folder/'cases.txt'),hashes['cases.txt'])
            self.assertEqual((BASE/'first/inputs.txt').read_bytes(),(BASE/'second/inputs.txt').read_bytes())

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            report(BASE/'pilot')

    def test_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            shutil.copytree(BASE/'first',p,dirs_exist_ok=True)
            path = p/'events.txt'
            raw = path.read_text()
            for old,new in [('CMD 4 6','CMD 4 9'),('STOP test_end','STOP heartbeat'),
                            ('RESULT 0','RESULT 1'),('CMD 63','CMD 65'),('HB ','HB -')]:
                self.assertIn(old,raw)
                path.write_text(raw.replace(old,new,1))
                with self.assertRaises(ValueError):
                    report(p)


if __name__=='__main__':
    unittest.main()
