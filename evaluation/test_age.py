"""Check the two frozen campaigns and reject mismatched policy, pose and time."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from age import BASE, report


class Age(unittest.TestCase):
    def test_observations(self):
        runs = []
        for n in ('first','second'):
            p = BASE/n
            r = report(p)
            self.assertEqual(r,json.loads((p/'report.json').read_text()))
            runs.append(r)
            rows={(x['pose'],x['policy']):x for x in r['cases']}
            for policy in ('age26','age44','lease'):
                near,far=rows['near',policy],rows['far',policy]
                self.assertEqual(near['outcome']=='renewed',policy=='age44')
                self.assertEqual(far['outcome']=='renewed',policy!='age26')
            self.assertLess(rows['near','age44']['witness_at_40ms_upper_mm'],2)
            self.assertEqual(rows['near','lease']['cap_us'],rows['near','age26']['cap_us'])
        self.assertEqual(runs[0]['binary'],runs[1]['binary'])
        self.assertEqual(runs[0]['revision'],runs[1]['revision'])

    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            shutil.copytree(BASE/'first',folder,dirs_exist_ok=True)
            path=folder/'events.txt'
            text=path.read_text()
            for old,new in [('CONFIG age26','CONFIG age44'),('STOP age','STOP lease'),
                            ('CMD 4 6','CMD 4 9'),('INJECT ','INJECT -'),('RESULT 0','RESULT 1')]:
                with self.subTest(old=old):
                    self.assertIn(old,text)
                    path.write_text(text.replace(old,new,1))
                    with self.assertRaises(ValueError):
                        report(folder)


if __name__=='__main__':
    unittest.main()
