"""Compare two full-cycle policies on an identical deterministic pose grid."""
from pathlib import Path
from fractions import Fraction
from math import dist, isqrt
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import random
import socket
import sys

from certify_commands import ROOT, S, radius, require, squared_distance, tip
sys.path.insert(0, str(ROOT/'cardiac'))
from mcsharry_igtl import pack_openigtlink_transform
from replay import BEAT, position


def cases():
    # 16 bends x 9 lateral angles x 8 insertion depths, each used exactly once.
    poses = list(itertools.product(range(-60, 1, 4), range(-20,21,5), range(-8,8,2)))
    random.Random(20261215).shuffle(poses)
    phase = 0
    for i, pose in enumerate([(0,0,6)]*3+poses):
        phase = (phase + (1,2,2,1,1,2,1)[i%7])%100
        center = position(BEAT[phase][0])
        packet = pack_openigtlink_transform('SG_NAGHAVI', *center, *pose,
                                            ts=300+i*.01, predict=True, balloon_cmd_atm=6.)
        yield pose, center, packet


def record(folder):
    digest = hashlib.sha256()
    with socket.create_connection(('127.0.0.1',18944),timeout=4) as sock, \
            sock.makefile('rb') as rx, gzip.open(folder/'poses.jsonl.gz','xb') as out:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        for _,_,packet in cases():
            digest.update(packet)
            sock.sendall(packet)
            line = rx.readline()
            require(line.endswith(b'\n'), 'incomplete capture')
            out.write(line)
    (folder/'input.txt').write_text(digest.hexdigest()+'\n')


def verify(folder):
    with (ROOT/'cardiac/naghavi.csv').open() as f:
        volumes = [Fraction(r['v_lv']) for r in csv.DictReader(f)]
    lo = (radius(min(volumes))-radius(75)).lo
    hi = (radius(max(volumes))-radius(75)).hi
    digest = hashlib.sha256()
    rows = []
    minimum = None
    with gzip.open(folder/'poses.jsonl.gz','rt') as stream:
        for i,(pose,center,packet) in enumerate(cases()):
            digest.update(packet)
            r = json.loads(next(stream),parse_float=Fraction)
            require(r['frames']==i+1 and r['os']=='QNX 8.0' and r['fixture']==r['predict']==1,i)
            require(tuple(r['cmd_joints'])==pose and dist(center,r['meas_vessel'])<1e-5,i)
            require(r['actuator'] in ('ESTOP','RUN') and r['balloon_cmd_atm']==6,i)
            if r['deflected'] or r['actuator']=='ESTOP':
                require(r['balloon_safe_atm']==0,('inflation',i))
            if i<3:
                require(r['actuator']==('RUN' if i==2 else 'ESTOP'),('warmup',i))
                continue
            if r['actuator']=='ESTOP':
                rows.append(None)
                continue
            q = tuple(r['safe_joints'])
            require(not r['breach'],('RUN with breach',i))
            lower = squared_distance(q,lo,hi).lo
            require(lower>=36*S,('uncertified',i))
            minimum = lower if minimum is None else min(minimum,lower)
            delta = [a-b for a,b in zip(tip(q),tip(pose))]
            squared = sum(x*x for x in delta)
            # Conservative integer bounds in millionths of a millimeter.
            rows.append((isqrt(max(0,squared.lo))//10**6, isqrt(squared.hi)//10**6+1))
        require(not stream.read(), 'extra rows')
    require(digest.hexdigest()==(folder/'input.txt').read_text().strip(), 'request mismatch')
    require(len(rows)==1152 and minimum is not None,'coverage')
    return rows,dict(accepted=len(rows)-rows.count(None),holds=rows.count(None),
                     clearance_lower_mm=(isqrt(minimum)//10**6-4000000)/1e6)


def compare(base):
    a, sphere = verify(base/'sphere')
    b, capsule = verify(base/'capsule')
    common = [(x,y) for x,y in zip(a,b,strict=True) if x and y]
    require(common,'no paired samples')
    lower = sum(x[0] for x,y in common)
    upper = sum(y[1] for x,y in common)
    require(lower>0,'no corrections')
    return dict(poses=len(a),sphere=sphere,capsule=capsule,paired=len(common),
                sphere_only=sum(bool(x) and not y for x,y in zip(a,b)),
                capsule_only=sum(bool(y) and not x for x,y in zip(a,b)),
                paired_sphere_mean_lower_mm=lower//len(common)/1e6,
                paired_capsule_mean_upper_mm=-(-upper//len(common))/1e6,
                paired_reduction_lower_percent=(10000*(lower-upper)//lower)/100,
                capsule_smaller=sum(y[1]<x[0] for x,y in common),
                sphere_smaller=sum(x[1]<y[0] for x,y in common))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--record',type=Path)
    args=p.parse_args()
    if args.record:
        record(args.record)
        print(verify(args.record)[1])
    else:
        print(json.dumps(compare(ROOT/'evidence/sweep'),indent=2))
