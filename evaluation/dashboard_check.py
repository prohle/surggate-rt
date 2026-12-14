"""Run against a fresh local --studio guest with no other dashboard clients."""
import json
import os
import time
import urllib.request

BASE = 'http://127.0.0.1:%d/' % int(os.environ.get('SURGGATE_UI_PORT','8790'))


def api(endpoint, body=None):
    req = urllib.request.Request(BASE+'api/'+endpoint,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=2) as response:
        return json.load(response)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def exercise():
    with urllib.request.urlopen(BASE,timeout=2) as response:
        check(b'l.deadline_us' in response.read(), 'missing lease UI')
    for mode in ('FREEZE','STALL','PAUSE'):
        before = api('qnx_status')
        check(before['actuator']=='RUN' and before['lease']['model']=='heart-v1','requires live RUN')
        if mode=='PAUSE':
            api('stream',dict(paused=True))
        else:
            api('fault',dict(mode=mode))
        time.sleep(.5)
        after = api('qnx_status')
        lease = after['lease']
        print(json.dumps(dict(mode=mode,prior_pid=before['pid'],pid=after['pid'],
                              actuator=after['actuator'],lease=lease)),flush=True)
        check(after['actuator']=='ESTOP' and lease['stop_pid']==before['pid'],'missing withdrawal')
        check((after['pid']==before['pid'])==(mode=='PAUSE') and after['pid']>0,'restart')
        expected = 'INPUT_TIMEOUT' if mode=='PAUSE' else 'WATCHDOG_PULSE_TIMEOUT'
        check(lease['reason'] in (expected,'LEASE_EXPIRED'),'confounded withdrawal')
        api('stream',dict(paused=False))
        time.sleep(.7)
        tick = api('tick')
        print(json.dumps(dict(rearm=tick['recovery'],seq=tick['qnx']['lease_seq'])),flush=True)
        check(tick['recovery']==['ESTOP','ESTOP','RUN'] and tick['qnx']['actuator']=='RUN','rearm')


if __name__=='__main__':
    exercise()
