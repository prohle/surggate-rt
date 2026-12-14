"""Each seeded fault must compile and fail a harness assertion, never alter tracked source."""
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
src = (ROOT/'qnx/live/authority.h').read_text()
faults = [
    ('late geometry comparison','now>=live_expiry-RESERVE','now>live_expiry-RESERVE'),
    ('late heartbeat comparison','now>=live_progress+WD','now>live_progress+WD'),
    ('spoofed pulse accepted','client.pid==pid','client.pid>0'),
    ('wrong owner accepted','info.pid==pid','info.pid>0'),
    ('two-frame rearm','reply==3?"RUN"','reply>=2?"RUN"'),
    ('missing commit-time recheck','now<m->valid_until-RESERVE','received<m->valid_until-RESERVE'),
    ('heartbeat replaces earlier deadline','live_expiry-RESERVE<wd','live_expiry-RESERVE>wd'),
    ('lost reply leaves authority','set_actuator("ESTOP","REPLY_LOST");','(void)0;'),
]
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp)
    subprocess.run([sys.executable,'qnx/lease/fixture.py',tmp],cwd=ROOT,check=True)
    for name,old,new in [('original','','')]+faults:
        if old and src.count(old)!=1:
            raise ValueError(f'Update mutation site for {name}')
        (dest/'authority.h').write_text(src.replace(old,new) if old else src)
        exe = dest/'probe'
        subprocess.run(['gcc','-std=gnu11','-Wall','-Wextra','-Werror','-O1',
                        '-I'+tmp,'-Iqnx/lease','evaluation/assurance/authority_test.c',
                        '-pthread','-lm','-o',exe],cwd=ROOT,check=True)
        p = subprocess.run([exe],cwd=dest,capture_output=True,timeout=15,env={'LC_ALL':'C'})
        if not old:
            p.check_returncode()
        elif p.returncode != -signal.SIGABRT or b'Assertion' not in p.stderr or b'authority_test.c' not in p.stderr:
            raise RuntimeError(f'{name} did not trigger a harness assertion: {p.stderr!r}')
        else:
            print('DETECTED',name)
