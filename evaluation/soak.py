"""Exercise the Studio guest with sustained traffic after each recovery."""
import json
from pathlib import Path
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from watchdog import query, require, trial, pack_openigtlink_transform


def status():
    return query(18950, b'STATUS\n')


def soak(policy):
    last = status()
    for index, mode in enumerate(['SILENCE', 'KILL', 'STALL', 'FREEZE'] * 3):
        print(json.dumps(dict(attempt=index+1, mode=mode, before=last)), flush=True)
        result = trial(mode)
        print(json.dumps(result), flush=True)
        require(result['old_pid'] == last['pid'], result)
        start = time.monotonic()
        with socket.create_connection(('127.0.0.1', 18944), timeout=2) as sock, sock.makefile('rb') as rx:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for i in range(1, 501):
                time.sleep(max(0, start+i*.01-time.monotonic()))
                sock.sendall(pack_openigtlink_transform('SG_NAGHAVI', -11., 0., 10., 0., 0., 6.,
                                                         ts=400+(6+i)*.01, balloon_cmd_atm=6.))
                reply = json.loads(rx.readline())
                require(reply.get('policy') == policy and reply['os'] == 'QNX 8.0'
                        and reply['actuator'] == 'RUN', (index, i, reply))
                if i == 1:
                    first = reply['frames']
                require(reply['frames'] == first+i-1, (index, i, reply))
            after = status()
        require(after['pid'] == result['new_pid'] and after['actuator'] == 'RUN'
                and after['watchdog_trips'] == last['watchdog_trips']+result['trips'], after)
        print(json.dumps(dict(policy=policy, replies=i, elapsed=time.monotonic()-start,
                              first=first, final=reply['frames'], after=after)), flush=True)
        last = after


if __name__ == '__main__':
    soak(sys.argv[1])
