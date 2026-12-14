"""Separate host process. Private simulator frames on loopback only."""
import csv
import json
import math
from pathlib import Path
import socket
import struct
import time

with (Path(__file__).resolve().parents[1]/'cardiac/naghavi.csv').open() as f:
    volume = [float(r['v_lv']) for r in csv.DictReader(f)]


def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def control(command='STATUS'):
    with socket.create_connection(('127.0.0.1', 18950), 2) as s:
        s.sendall((command+'\n').encode())
        with s.makefile('rb') as f:
            data = json.loads(f.readline(65536))
        data.pop('lines', None)
        return data


def packet(i, limiting=False, offset=0):
    phase = 2*i % 100
    u = (750*volume[phase]/math.pi)**(1/3)-(750*75/math.pi)**(1/3)
    q = (-34., 3.5, .5) if limiting else (30., 0., 0.)
    return struct.pack('>H12s20sIIQQ12f', 2, b'TRANSFORM', f'SG_NAGHAVI:{phase:02}'.encode(),
                       200+i//100, (i%100 << 32)//100, 48, 0,
                       *q, 0, 1, 6, 0, 0, 1, -11-.8*u+offset, 0, 10+.6*u)


def stream(s, f, start, count, limiting=False):
    due = time.monotonic_ns()
    for j in range(count):
        time.sleep(max(0, due-time.monotonic_ns())/1e9)
        sent = time.monotonic_ns()
        due = max(due+10_000_000, sent+5_000_000)
        raw = packet(start+j, limiting)
        s.sendall(raw)
        reply = json.loads(f.readline())
        emit('frame', packet=raw.hex(), reply=reply, host_send_ns=sent, host_reply_ns=time.monotonic_ns())
        if reply.get('actuator') != ('ESTOP' if j<2 else 'RUN'):
            emit('unexpected', **control())
        require(reply['os']=='QNX 8.0' and reply['lease_seq'] and
                reply['actuator']==('ESTOP' if j<2 else 'RUN'), 'unexpected rearm')
    return reply


def run():
    i = 0
    for mode in ('FREEZE','STALL','CRASH','SILENCE','OFF_MODEL','MALFORMED','DUPLICATE','DISCONNECT'):
        emit('begin', mode=mode)
        restart = mode in ('FREEZE','STALL','CRASH')
        with socket.create_connection(('127.0.0.1',18944),2) as s, s.makefile('rb') as f:
            last = stream(s,f,i,4,restart)
            i += 4
            before = control()
            emit('armed', **before)
            require(before['actuator']=='RUN' and before['lease']['seq']==last['lease_seq'], 'missing authority')
            if restart:
                trigger = control('KILL' if mode=='CRASH' else mode)
                emit('inject', **trigger)
                require(trigger.get('ok'), 'injection failed')
            elif mode=='OFF_MODEL':
                raw = packet(i,offset=.1)
                i += 1
                s.sendall(raw)
                denied = json.loads(f.readline())
                emit('denied', packet=raw.hex(), reply=denied)
                require(not denied['lease_seq'] and denied['actuator']=='ESTOP', 'off-model accepted')
            elif mode in ('MALFORMED','DUPLICATE'):
                s.sendall(bytes(106) if mode=='MALFORMED' else packet(i-1))
                require(f.read(1)==b'', 'malformed session remained open')
            elif mode=='DISCONNECT':
                s.shutdown(socket.SHUT_WR)
            end = time.monotonic()+3
            while time.monotonic()<end:
                after = control()
                if after['actuator']=='ESTOP' and (not restart or (
                        after['pid'] not in (0,before['pid']) and after['fault']['ready_ms']>0)):
                    break
                time.sleep(.005)
            else:
                emit('timeout', **after)
                raise TimeoutError(mode)
            emit('withdrawn', **after)
            stop = after['lease']
            require(stop['stop_pid']==before['pid'] and stop['stop_seq']==last['lease_seq']
                    and last['accepted_us']<=stop['stop_us']<=last['valid_until_us']-3000
                    and stop['stop_us']<=stop['stop_limit_us']+5000, 'wrong or late withdrawal')
            if not restart:
                require(after['pid']==before['pid'], 'unplanned restart')
        with socket.create_connection(('127.0.0.1',18944),2) as s, s.makefile('rb') as f:
            stream(s,f,i,63)
            i += 63
            recovered = control()
            emit('recovered', **recovered)
            require(recovered['pid']==after['pid'] and recovered['actuator']=='RUN','recovery interrupted')
        i = ((i+99)//100)*100
    emit('complete')


if __name__=='__main__':
    run()
