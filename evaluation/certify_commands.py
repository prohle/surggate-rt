"""Continuous held-point certificate for logged QNX decimal commands. Standard library only."""
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from math import factorial, isqrt
from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
S = 10**24


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


class Box:
    """Closed real interval in units of 1/S. Round all operations outwards."""
    def __init__(self, lo, hi):
        require(lo <= hi, (lo, hi))
        self.lo, self.hi = lo, hi

    @staticmethod
    def of(x):
        if isinstance(x, Box):
            return x
        r = Fraction(x)*S
        return Box(r//1, -(-r//1))

    def __add__(self, x):
        x = Box.of(x)
        return Box(self.lo + x.lo, self.hi + x.hi)

    __radd__ = __add__

    def __neg__(self):
        return Box(-self.hi, -self.lo)

    def __sub__(self, x):
        return self + (-Box.of(x))

    def __rsub__(self, x):
        return Box.of(x) + (-self)

    def __mul__(self, x):
        x = Box.of(x)
        p = [a*b for a in (self.lo, self.hi) for b in (x.lo, x.hi)]
        return Box(min(p)//S, -(-max(p)//S))

    __rmul__ = __mul__

    def divide(self, n):
        require(isinstance(n, int) and n > 0, n)
        return Box(self.lo//n, -(-self.hi//n))


def atan_inverse(n):
    # Alternating bounds through terms 21 and 22 of atan(1/n).
    a = sum(Fraction((-1)**k, (2*k+1)*n**(2*k+1)) for k in range(22))
    return Box(Box.of(a).lo, Box.of(a + Fraction(1, 45*n**45)).hi)


PI = 16*atan_inverse(5) - 4*atan_inverse(239)


@lru_cache(None)
def radius(v):
    # An approximate cube root proposes a bin. Two exact checks certify it.
    v = Fraction(v)
    scale = 10**10
    k = int(float(750*v/Fraction('3.141592653589793'))**(1/3)*scale)
    require(k**3*PI.hi <= 750*v*S*scale**3 <= (k+1)**3*PI.lo, v)
    return Box(k*(S//scale), (k+1)*(S//scale))


def series(q, offset):
    # cos, sinc and (1-cos)/theta^2 at q=theta^2. The tail for q<=4
    # is bounded by the first omitted term, since subsequent terms decrease.
    require(0 <= q.lo <= q.hi <= 4*S, q.hi)
    y = Box.of(0)
    for i in reversed(range(16)):
        y = Box.of(Fraction((-1)**i, factorial(2*i+offset))) + y*q
    err = -(-(4**16*S)//factorial(32+offset))
    return y + Box(-err, err)


@lru_cache(None)
def tip(joints):
    a, b, insertion = joints
    x, y = ((PI*a).divide(180), (PI*b).divide(180))
    q = x*x + y*y
    if q.hi < S//10**12:
        return Box.of(0), Box.of(0), Box.of(6-insertion)
    require(q.lo >= S//10**12, 'ambiguous straight-tip branch')
    cos, sinc, cosc = (series(q, i) for i in range(3))
    scale = 26*cosc + sinc*insertion
    return x*scale, y*scale, 32-26*sinc-cos*insertion


@lru_cache(None)
def knot_distance(joints, v):
    x, y, z = tip(joints)
    u = radius(v)-radius(75)
    dx, dz = x+11+(4*u).divide(5), z-10-(3*u).divide(5)
    return dx*dx + y*y + dz*dz


@lru_cache(None)
def squared_distance(joints, start, stop):
    x, y, z = tip(joints)
    x, z = x+11, z-10
    # Project onto the unit motion axis and clamp to the reachable segment.
    projection = (-4*x+3*z).divide(5)
    def clamp(t):
        return min(stop, max(start, t))
    u = Box(clamp(projection.lo), clamp(projection.hi))
    dx, dz = x+(4*u).divide(5), z-(3*u).divide(5)
    return dx*dx + y*y + dz*dz


def certify(folder, name, volumes):
    path = folder / (name+'.jsonl.gz')
    results = []
    origin = radius(75)
    with gzip.open(path, 'rt') as stream:
        for speed in (1, 2):
            count, minimum, witness, upper, misses = 0, None, None, None, 0
            for i in range(3000):
                r = json.loads(next(stream), parse_float=Fraction)
                require(r['frames'] == (6001 if name == 'prediction' else 1)+i+3000*(speed-1), 'frame discontinuity')
                require(r['os'] == 'QNX 8.0' and r['fixture'] == 1 and
                        r['predict'] == int(name == 'prediction'), (name, i))
                require(r['actuator'] in ('ESTOP', 'RUN'), i)
                phase = radius(volumes[(i*speed)%100])-origin
                center = (-11-(4*phase).divide(5), Box.of(0), 10+(3*phase).divide(5))
                for measured, ideal in zip(r['meas_vessel'], center, strict=True):
                    delta = ideal - measured
                    require(-S//10**5 <= delta.lo <= delta.hi <= S//10**5, ('phase', i))
                expected = [-34, Fraction(7, 2), Fraction(1, 2)] if (i//500)%2 else [0, 0, 6]
                require(r['cmd_joints'] == expected, ('command', i))
                require(r['balloon_cmd_atm'] == 6, ('inflation request', i))
                window = [volumes[(i*speed+j)%100] for j in range(3*speed+1)]
                raw = [knot_distance(tuple(expected), v) for v in window]
                if min(d.hi for d in raw) < 36*S:
                    misses += 1
                else:
                    require(min(d.lo for d in raw) >= 36*S, ('uncertain raw margin', i))
                if r['actuator'] == 'ESTOP':
                    require(r['balloon_safe_atm'] == 0, i)
                    continue
                require(r['breach'] == 0, i)
                joints = tuple(r['safe_joints'])
                for reported, reconstructed in zip(r['safe_tip'], tip(joints), strict=True):
                    diff = reconstructed-reported
                    require(-S//10**6 <= diff.lo <= diff.hi <= S//10**6, ('tip', i))
                lo = (radius(min(window))-origin).lo
                hi = (radius(max(window))-origin).hi
                d2 = squared_distance(joints, lo, hi)
                endpoint = min(knot_distance(joints, v).hi for v in window)
                if upper is None or endpoint < upper:
                    upper = endpoint
                require(d2.lo >= 36*S, (speed, i, 'margin not certified'))
                if minimum is None or d2.lo < minimum:
                    minimum, witness = d2.lo, i
                count += 1
            require(count == 2998, (name, speed, count))
            # Floor to six decimal places. S = 10^24.
            micro = isqrt(minimum)//10**6 - 4000000
            ceiling = isqrt(upper-1)//10**6 + 1 - 4000000
            require(micro <= ceiling <= micro+1, ('minimum enclosure', micro, ceiling))
            results.append(dict(speed=speed, accepted=count, holds=3000-count,
                                sampled_request_misses=misses,
                                clearance_upper_mm=str(Decimal(ceiling)/1000000),
                                clearance_lower_mm=str(Decimal(micro)/1000000),
                                limiting_frame_zero_based=witness))
        require(not stream.read(), 'extra rows')
    require(sum(r['sampled_request_misses'] for r in results) == 1875, 'request count')
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), results=results)


def report(folder):
    for line in (folder/'sha256.txt').read_text().splitlines():
        digest, path = line.split()
        if path.startswith('qnx/src/'):
            require(hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == digest, path)
    arm, actuator = [json.loads(line) for line in (folder/'after.txt').read_text().splitlines()[:2]]
    require(arm['frames'] == 12000 and arm['breaches'] == 0 and
            arm['actuator'] == actuator['state'] == 'ESTOP' and
            actuator['reason'] == 'INPUT_TIMEOUT' and actuator['watchdog_trips'] == 0,
            'incomplete or interrupted isolated capture')
    src = ROOT/'cardiac/naghavi.csv'
    with src.open() as f:
        volumes = [Fraction(row['v_lv']) for row in csv.DictReader(f)]
    require(len(volumes) == 100 and min(volumes) > 0, 'invalid cycle')
    data = {key: certify(folder, key, volumes) for key in ('control', 'prediction')}
    lower = Decimal(data['prediction']['results'][1]['clearance_lower_mm'])
    upper = Decimal(data['control']['results'][1]['clearance_upper_mm'])
    require(lower-upper > 1, '2x improvement did not exceed one mm')
    return dict(csv_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                double_speed_gain_lower_mm=str(lower-upper), **data)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'evidence/commands')
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    data = report(args.folder)
    if args.check:
        require(data == json.loads((args.folder/'certificate.json').read_text()), 'certificate drift')
    print(json.dumps(data, indent=2))
