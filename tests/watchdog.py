"""Isolated QNX guest only. Every injected fault must start from verified RUN."""
import json
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cardiac'))
from mcsharry_igtl import pack_openigtlink_transform


def query(port, data):
    with socket.create_connection(('127.0.0.1', port), timeout=2) as sock:
        sock.sendall(data)
        with sock.makefile('rb') as stream:
            return json.loads(stream.readline())


def require(ok, detail):
    if not ok:
        raise AssertionError(detail)


def trial(mode, port=18944, supervisor=18950):
    def status():
        return query(supervisor, b'STATUS\n')

    def frame(i):
        data = pack_openigtlink_transform('SG_NAGHAVI', -11., 0., 10., 0., 0., 6.,
                                          ts=400+i*.01, balloon_cmd_atm=6.)
        reply = query(port, data)
        require(reply['os'] == 'QNX 8.0', reply)
        if reply['actuator'] == 'ESTOP':
            require(reply['balloon_safe_atm'] == 0, reply)
        return reply['actuator']

    for i in range(4):
        frame(i)
    before = status()
    require(before['actuator'] == 'RUN' and before['pid'] > 0, before)
    if mode != 'SILENCE':
        require(query(supervisor, (mode+'\n').encode())['ok'], mode)
    deadline = time.monotonic()+3
    stopped = None
    while time.monotonic() < deadline:
        current = status()
        if current['actuator'] == 'ESTOP':
            stopped = stopped or current
            if mode == 'SILENCE':
                require(current['actuator_reason'] == 'INPUT_TIMEOUT', current)
                break
            if current['pid'] not in (0, before['pid']) and current['fault']['ready_ms'] > 0:
                break
        time.sleep(.005)
    else:
        raise AssertionError((mode, 'no confirmed stop and ready state', current))
    require((current['pid'] == before['pid']) == (mode == 'SILENCE'), current)
    trips = current['watchdog_trips'] - before['watchdog_trips']
    require(trips == int(mode in ('STALL', 'FREEZE')), current)
    states = [frame(i) for i in range(4, 7)]
    after = status()
    require(states == ['ESTOP', 'ESTOP', 'RUN'] and after['actuator'] == 'RUN'
            and after['pid'] == current['pid'], (states, after))
    ms = None if mode == 'SILENCE' else after['fault']['estop_ms']
    if ms is not None:
        require(0 < ms <= 60., (mode, ms))
    return dict(mode=mode, old_pid=before['pid'], before=before['actuator'],
                stopped=stopped['actuator'], reason=stopped['actuator_reason'],
                new_pid=after['pid'], frames=states, after=after['actuator'],
                trips=trips, estop_ms=ms)


if __name__ == '__main__':
    for fault in ['SILENCE', 'KILL', 'STALL'] + ['FREEZE']*10:
        print(json.dumps(trial(fault)), flush=True)
