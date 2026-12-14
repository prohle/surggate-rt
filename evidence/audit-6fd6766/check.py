"""Run from 6fd6766 repo root with exclusive access to disposable QNX guest only."""
import json, socket, time, sys
sys.path.insert(0, 'cardiac')
from mcsharry_igtl import pack_openigtlink_transform

def request(port, data):
    with socket.create_connection(('127.0.0.1',port),timeout=2) as sock:
        sock.sendall(data)
        with sock.makefile('rb') as stream:
            return json.loads(stream.readline())

def status():
    return request(18950,b'STATUS\n')

def frame(i):
    out=request(18944,pack_openigtlink_transform('SG_NAGHAVI',-11.,0.,10.,0.,0.,6.,ts=100+i*.01))
    assert out['os']=='QNX 8.0'
    return out['actuator']

for j in range(10):
    for i in range(4):
        frame(10*j+i)
    before=status()
    assert before['actuator']=='RUN'
    assert request(18950,b'FREEZE\n')['ok']
    start=time.monotonic()
    while time.monotonic()-start<2:
        stopped=status()
        if stopped['actuator']=='ESTOP' and stopped['watchdog_trips']>before['watchdog_trips']:
            break
        time.sleep(.002)
    else:
        raise RuntimeError('No watchdog stop')
    time.sleep(.22)
    ready=status()
    assert ready['pid'] not in (0,before['pid']) and ready['actuator']=='ESTOP'
    frames=[frame(10*j+i) for i in range(4,7)]
    after=status()
    print(json.dumps(dict(trial=j+1,old_pid=before['pid'],before=before['actuator'],stopped=stopped['actuator'],
          reason=stopped['actuator_reason'],new_pid=ready['pid'],frames=frames,after=after['actuator'],
          trips=after['watchdog_trips'],fault=after['fault'])),flush=True)
    assert frames==['ESTOP','ESTOP','RUN'] and after['actuator']=='RUN'
