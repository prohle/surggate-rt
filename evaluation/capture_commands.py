"""Record guest replies for the held-command certificate. Run against an isolated guest."""
from pathlib import Path
import argparse
import gzip
import json
import socket
import sys
import time
import hashlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'cardiac'))
from replay import BEAT, position
from mcsharry_igtl import pack_openigtlink_transform


def capture(out):
    for enabled, name in ((False, 'control'), (True, 'prediction')):
        time.sleep(1)
        digest = hashlib.sha256()
        with socket.create_connection(('127.0.0.1', 18944), timeout=4) as sock, \
             sock.makefile('rb') as rx, gzip.open(out / (name+'.jsonl.gz'), 'xb') as log:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for speed in (1, 2):
                for i in range(3000):
                    joints = (-34., 3.5, .5) if (i//500)%2 else (0., 0., 6.)
                    center = position(BEAT[(speed*i) % 100][0])
                    request = pack_openigtlink_transform('SG_NAGHAVI', *center, *joints,
                                ts=speed*100+i*.01, predict=enabled, balloon_cmd_atm=6.)
                    digest.update(request)
                    sock.sendall(request)
                    raw = rx.readline()
                    if not raw:
                        raise ConnectionError(f'{name} {speed}x frame {i}: guest closed the connection')
                    reply = json.loads(raw)
                    if reply.get('os') != 'QNX 8.0' or reply.get('predict') != int(enabled):
                        raise ValueError(reply)
                    log.write(raw)
        print(name, '6000 requests SHA256', digest.hexdigest(), flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output', type=Path)
    capture(ap.parse_args().output)
