"""Bracket the earliest possible 2 mm margin miss for a fixed logged tip.

This counterfactual changes hold duration only. It does not measure a QNX deadline.
"""
import csv
import gzip
import json
from fractions import Fraction

from certify_commands import (ROOT, S, knot_distance, radius, report, require,
                              squared_distance)


def bracket(rows, volumes, speed):
    # The first frame for each identical (start phase, command) is a witness.
    commands = {}
    for i, r in enumerate(rows):
        if r['actuator'] == 'RUN':
            commands.setdefault((i*speed % 100, tuple(r['safe_joints'])), i)

    def check(us):
        n, remainder = divmod(us*speed, 10000)
        alpha = Fraction(remainder, 10000)
        windows = {}
        for phase, joints in commands:
            if phase not in windows:
                knots = [volumes[(phase+j) % 100] for j in range(n+1)]
                end = knots[-1]*(1-alpha) + volumes[(phase+n+1) % 100]*alpha
                knots.append(end)
                lo = (radius(min(knots))-radius(75)).lo
                hi = (radius(max(knots))-radius(75)).hi
                windows[phase] = lo, hi, knots
            lo, hi, knots = windows[phase]
            if squared_distance(joints, lo, hi).lo < 36*S:
                # An inconclusive lower bound alone never counts as a miss.
                require(any(knot_distance(joints, v).hi < 36*S for v in knots),
                        ('unresolved interval', us, phase))
                return commands[phase, joints]
        return None

    # All-prefix clearance is monotone in duration even when the tip later clears.
    left, right = 30000, 80000
    require(check(left) is None and check(right) is not None, 'unbracketed')
    while right-left > 1:
        mid = (left+right)//2
        if check(mid) is None:
            left = mid
        else:
            right = mid
    return dict(all_clear_through_us=left, miss_by_us=right,
                witness_frame_zero_based=check(right), unique_phase_command_pairs=len(commands))


def audit(folder):
    require(report(folder) == json.loads((folder/'certificate.json').read_text()),
            'base certificate mismatch')
    with (ROOT/'cardiac/naghavi.csv').open() as f:
        volumes = [Fraction(row['v_lv']) for row in csv.DictReader(f)]
    result = {}
    for name in ('control', 'prediction'):
        with gzip.open(folder/(name+'.jsonl.gz'), 'rt') as f:
            rows = [json.loads(line, parse_float=Fraction) for line in f]
        result[name] = [bracket(rows[j:j+3000], volumes, speed)
                        for j, speed in [(0, 1), (3000, 2)]]
    return result


if __name__ == '__main__':
    folder = ROOT/'evidence/commands'
    result = audit(folder)
    require(result == audit(folder/'repeat'), 'captures disagree')
    print(json.dumps(result, indent=2))
