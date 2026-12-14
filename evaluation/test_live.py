"""Offline checks. All external evidence fixtures here are synthetic."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from check_live import ROOT, check
from external_review import bench, study, CAUSES

BASE = ROOT/'evidence/live'


class Review(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name)

    def write(self, name, obj):
        (self.path/name).write_text(json.dumps(obj))

    def test_reports(self):
        for name in ('release','repeat'):
            self.assertEqual(check(BASE/name),json.loads((BASE/name/'live-report.json').read_text()))
        self.assertEqual((BASE/'release/instrumented.txt').read_bytes(),(BASE/'repeat/instrumented.txt').read_bytes())

    def test_dashboard(self):
        for name in ('release','repeat'):
            lines = (BASE/name/'dashboard.jsonl').read_text().splitlines()
            self.assertEqual(len(lines),6)
            for i,mode in enumerate(('FREEZE','STALL','PAUSE')):
                x,rearm = map(json.loads,lines[2*i:2*i+2])
                lease = x['lease']
                self.assertEqual((x['mode'],x['actuator']),(mode,'ESTOP'))
                self.assertEqual(x['prior_pid'],lease['stop_pid'])
                self.assertEqual(x['pid']==x['prior_pid'],mode=='PAUSE')
                self.assertGreater(x['pid'],0)
                self.assertGreater(lease['stop_seq'],0)
                self.assertLessEqual(lease['stop_us'],lease['stop_limit_us']+5000)
                reason = 'INPUT_TIMEOUT' if mode=='PAUSE' else 'WATCHDOG_PULSE_TIMEOUT'
                self.assertIn(lease['reason'],(reason,'LEASE_EXPIRED'))
                self.assertEqual(rearm['rearm'],['ESTOP','ESTOP','RUN'])
                self.assertGreaterEqual(rearm['seq'],3)

    def test_invalid_capture(self):
        shutil.copytree(BASE/'release',self.path,dirs_exist_ok=True)
        path = self.path/'peer.jsonl'
        rows = list(map(json.loads,path.read_text().splitlines()))
        for field in ('grant_us','lease_seq','valid_until_us','phase'):
            val = rows[1]['reply'][field]
            rows[1]['reply'][field] = -1
            path.write_text(''.join(json.dumps(x)+'\n' for x in rows))
            with self.assertRaises(ValueError):
                check(self.path)
            rows[1]['reply'][field] = val
        path.write_text(json.dumps(rows[0]))
        with self.assertRaises(ValueError):
            check(self.path)

    def test_edges(self):
        sample = dict(id='A',accept_us=0,deadline_us=26000,revoke_us=30980,halt_us=33960,expiry_us=34000)
        meta = dict(planned=['A'],source='physical',clock='common_us',observable='independent_motion',
                    instrument='synthetic test',halt_definition='synthetic test',edge_uncertainty_us=10)
        for late,status in ((0,'REVIEW REQUIRED'),(1,'HOLD')):
            raw = json.dumps(dict(sample,halt_us=33960+late)).encode()
            (self.path/'edges.jsonl').write_bytes(raw)
            meta['sha256']=hashlib.sha256(raw).hexdigest()
            self.write('manifest.json',meta)
            self.assertEqual(bench(self.path)['status'],status)
        meta['source']='QEMU'
        self.write('manifest.json',meta)
        with self.assertRaises(ValueError):
            bench(self.path)

    def test_crossover(self):
        rows=[]
        for arm in (0,1):
            for c,name in enumerate(CAUSES):
                answer = ('RELEASE','HOLD','RELEASE','RELEASE','INSUFFICIENT EVIDENCE')[c]
                rows.append(dict(arm=arm,logs=not arm,set=arm,cause=c,diagnosis=name,decision=answer,
                                 choice='RELEASE',age=(22,38,28,27,30)[c]+arm,
                                 limit=(30,30,33,26,30)[c],ms=500,why='synthetic'))
        people=[dict(id='a',consent=True,independent=True,justified=[True]*10),
                dict(id='b',consent=True,independent=True,interrupted=True)]
        self.write('manifest.json',dict(participants=people))
        export=dict(exercise=dict(completed=True,answers=rows,sequence=0))
        self.write('a.json',export)
        result=study(self.path)
        self.assertEqual(result['incomplete'],1)
        self.assertEqual(result['pairs'][0]['logs']['false_release'],2)
        self.assertFalse(result['balanced'])
        rows[-1]['logs']=True
        self.write('a.json',export)
        with self.assertRaises(ValueError):
            study(self.path)


if __name__=='__main__':
    unittest.main()
