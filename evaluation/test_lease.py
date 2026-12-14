"""Reject changed evidence, even when the individual fields look plausible."""
from leases import BASE, report, trial
from unittest import TestCase,main
import hashlib,subprocess,sys
from tempfile import TemporaryDirectory
from pathlib import Path
from shutil import copytree

release=BASE/'release'
raw=(release/'events.txt').read_text()
case=raw.split('CASE ')[2].splitlines()[1:]
plan=(release/'cases.txt').read_text().splitlines()[1]

class DecisionTests(TestCase):
    def test_authorized_build(self):
        studio=BASE/'studio'
        root=BASE.parents[1]
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/'src'
            copytree(root/'qnx/src',src)
            patch=(root/'qnx/studio-v2.patch').read_bytes()
            self.assertIn(hashlib.sha256(patch).hexdigest()+'  qnx/studio.patch', (studio/'sha256.txt').read_text())
            subprocess.run(['patch','-s','--batch','--fuzz=0','-p0'],cwd=src,input=patch,check=True)
            subprocess.run([sys.executable,root/'qnx/scripts/studio_policy.py',src/'surggate_rt.c'],check=True)
            for line in (studio/'instrumented.txt').read_text().splitlines():
                digest,name=line.split()
                if name.startswith('src/'):
                    self.assertEqual(hashlib.sha256((Path(tmp)/name).read_bytes()).hexdigest(),digest)

    def test_matched(self):
        rows=report(release)['cases']
        self.assertEqual(rows[0]['decision'],'HOLD')
        self.assertTrue(all(r['decision']=='RELEASE' for r in rows[1:]))
        self.assertLess(rows[0]['periods'][0]['witness_upper_mm'],2)
        self.assertGreater(rows[1]['periods'][0]['through_brake_mm'],2)
        self.assertEqual(rows[0]['input_sha256'],rows[1]['input_sha256'])

    def test_altered_command(self):
        for field,delta in [(1,-1),(2,-1),(3,1000),(4,999999),(5,1000),(6,-1),(7,1),(10,1)]:
            changed=case.copy()
            i=next(i for i,line in enumerate(case) if line.startswith('CMD 4 '))
            values=case[i].split()
            values[field]=str((int if field<7 else float)(values[field])+delta)
            changed[i]=' '.join(values)
            try:row=trial(changed,plan,2)
            except ValueError:continue
            self.assertNotEqual(row['decision'],'RELEASE',field)

    def test_late(self):
        result=trial([x.replace('STOP lease 13639292','STOP lease 13649000') for x in case],plan,2)
        self.assertIn('late revocation',result['failed'])
        self.assertIn('outside envelope',result['failed'])

    def test_partial(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)/'capture'
            copytree(release,d)
            (d/'events.txt').write_text(raw.split('CASE 3\n')[0].rsplit('RESULT',1)[0])
            rows=report(d)['cases']
            self.assertTrue(all(x['decision']=='INSUFFICIENT EVIDENCE' for x in rows[1:]))

    def test_missing_probe(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)/'capture'
            copytree(release,d)
            (d/'events.txt').write_text(raw.replace('15161193 4','15161193 0'))
            self.assertIn('missing observer',report(d)['cases'][3]['failed'])

if __name__=='__main__':main()
