"""Verify the evidence builds, including failure controls for trace/reply matching."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from check_timeline import ROOT, check


class TimelineTests(unittest.TestCase):
    def test_build_inputs(self):
        for name in ['timeline','timeline/cycle','cycle','timeline/studio','capsule','sweep/sphere','sweep/capsule','sweep/studio','sweep/interrupted']:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                folder = ROOT/'evidence'/name
                shutil.copytree(ROOT/'qnx/src', Path(tmp)/'src')
                for part in ('cycle','capsule','timeline','studio'):
                    if f'qnx/{part}.patch' in (folder/'sha256.txt').read_text():
                        subprocess.run(['patch','--batch','--fuzz=0','-p0'],
                                       cwd=Path(tmp)/'src',check=True,stdout=subprocess.PIPE,
                                       input=(ROOT/f'qnx/{part}.patch').read_bytes())
                for line in (folder/'instrumented.txt').read_text().splitlines():
                    digest, path = line.split()
                    if path.startswith('src/'):
                        self.assertEqual(hashlib.sha256((Path(tmp)/path).read_bytes()).hexdigest(),digest)

    def test_studio_routing(self):
        folder = ROOT/'evidence/timeline/studio'
        self.assertEqual(check(folder), json.loads((folder/'timeline.json').read_text()))

    def test_no_false_pass(self):
        for tag in ('SG_STALL','SG_STOP','SG_ACCEPT','SG_PROBE','SURGGATE_WD_TRIP'):
            with self.subTest(tag=tag), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)/'trial'
                shutil.copytree(ROOT/'evidence/timeline',folder)
                p = folder/'STALL.txt'
                p.write_text(p.read_text().replace(tag,'REMOVED'))
                with self.assertRaises(ValueError):
                    check(folder)

    def test_recovery_interrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'trial'
            shutil.copytree(ROOT/'evidence/timeline',folder)
            p = folder/'FREEZE.jsonl'
            rows = [json.loads(line) for line in p.read_text().splitlines()]
            rows[-2]['actuator']='ESTOP'
            p.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            with self.assertRaisesRegex(ValueError,'recovery'):
                check(folder)


if __name__=='__main__':
    unittest.main()
