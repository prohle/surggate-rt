"""One isolated QNX experiment. JSONL is flushed before each assertion."""
import argparse
import json
from pathlib import Path
import socket
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tests'))
from watchdog import query, require
from replay import BEAT, position
from mcsharry_igtl import pack_openigtlink_transform


def emit(event, **data):
    print(json.dumps(dict(event=event, **data)), flush=True)


def status(event):
    s = query(18950, b'STATUS\n')
    s.pop('lines', None)
    emit(event, **s)
    return s


def frame(i, conn=None):
    phase = 2*i % 100
    packet = pack_openigtlink_transform('SG_NAGHAVI', *position(BEAT[phase][0]),
                                        -34., 3.5, .5, ts=200+i*.01,
                                        predict=True, balloon_cmd_atm=6.)
    if conn is None:
        r = query(18944, packet)
    else:
        sock, rx = conn
        sock.sendall(packet)
        r = json.loads(rx.readline())
    emit('reply', phase=phase, **r)
    require(r['os']=='QNX 8.0' and r['balloon_safe_atm']==0, r)
    return r['actuator']


def trial(mode):
    emit('trial', mode=mode)
    for i in range(4):
        frame(i)
    before = status('before')
    require(before['actuator']=='RUN', 'initial RUN absent')
    trigger = query(18950, (mode+'\n').encode())
    emit('inject', **trigger)
    require(trigger['ok'], trigger)
    deadline = time.monotonic()+2
    while time.monotonic() < deadline:
        s = query(18950, b'STATUS\n')
        if s['actuator']=='ESTOP' and s['pid'] not in (0, before['pid']) and s['fault']['ready_ms']>0:
            break
        time.sleep(.005)
    else:
        raise RuntimeError('replacement did not start')
    stopped = status('stopped')
    require(stopped['actuator']=='ESTOP' and stopped['pid']==s['pid'], stopped)
    require(stopped['watchdog_trips']==before['watchdog_trips']+1, stopped)
    with socket.create_connection(('127.0.0.1',18944), timeout=2) as sock, sock.makefile('rb') as rx:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn = sock, rx
        require([frame(i,conn) for i in range(4,7)]==['ESTOP','ESTOP','RUN'], 'rearm failed')
        start = time.monotonic()
        for j in range(1, 61):
            time.sleep(max(0, start+j*.01-time.monotonic()))
            require(frame(6+j,conn)=='RUN', ('lost RUN', j))
    after = status('after')
    require(after['actuator']=='RUN' and after['pid']==stopped['pid'] and
            after['watchdog_trips']==stopped['watchdog_trips'], after)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode', choices=['FREEZE','STALL'])
    trial(ap.parse_args().mode)
