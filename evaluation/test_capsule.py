"""Exercise the compiled policy, its fail-closed branch and the paired evidence."""
import gzip
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

from pose_sweep import ROOT, pack_openigtlink_transform, verify


class CapsuleTests(unittest.TestCase):
    def test_studio_matches_capsule(self):
        baseline = verify(ROOT/'evidence/sweep/capsule')
        self.assertEqual(baseline,verify(ROOT/'evidence/sweep/studio'))

    def test_unsafe_reply_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            src = ROOT/'evidence/sweep/capsule'
            shutil.copy(src/'input.txt',folder)
            with gzip.open(src/'poses.jsonl.gz','rt') as f:
                rows = [json.loads(next(f)) for _ in range(4)]
            rows[3].update(actuator='RUN',breach=0,safe_joints=[-45,0,2],balloon_safe_atm=0)
            with gzip.open(folder/'poses.jsonl.gz','wt') as f:
                for r in rows:
                    print(json.dumps(r),file=f)
            with self.assertRaisesRegex(ValueError,'uncertified'):
                verify(folder)

    def test_center_outside_model_stops_and_requires_rearm(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)/'surggate_rt.c'
            shutil.copy(ROOT/'qnx/src/surggate_rt.c',source)
            subprocess.run(['patch','--batch','--fuzz=0','-p0'],cwd=temp,check=True,
                           input=(ROOT/'qnx/capsule.patch').read_bytes(),stdout=subprocess.PIPE)
            executable = Path(temp)/'controller'
            subprocess.run(['gcc','-O2','-Wall','-Wextra',source,'-o',executable,
                            '-lm','-lpthread'],check=True)
            with socket.socket() as candidate:
                candidate.bind(('127.0.0.1',0))
                addr=candidate.getsockname()
            child=subprocess.Popen([executable,str(addr[1])],cwd=temp,stdout=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    try:
                        sock=socket.create_connection(addr,timeout=1)
                        break
                    except ConnectionRefusedError:
                        time.sleep(.01)
                else:
                    self.fail('Linux controller not reachable')
                states=[]
                with sock, sock.makefile('rb') as rx:
                    for i,y in enumerate([0,0,0,.1,0,0,0]):
                        frame=pack_openigtlink_transform('SG_NAGHAVI',-11,y,10,0,0,6,
                                                         ts=200+i*.01,balloon_cmd_atm=6.)
                        sock.sendall(frame)
                        row=json.loads(rx.readline())
                        states.append(row['actuator'])
                        if i==3:
                            self.assertEqual((row['breach'],row['balloon_safe_atm']),(1,0))
                self.assertEqual(states,['ESTOP','ESTOP','RUN','ESTOP','ESTOP','ESTOP','RUN'])
            finally:
                child.terminate()
                child.wait(timeout=3)


if __name__=='__main__':
    unittest.main()
