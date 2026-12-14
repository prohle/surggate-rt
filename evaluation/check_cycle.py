"""Reconstruct every accepted tip, then minimize over the entire replay cycle."""
from pathlib import Path
from fractions import Fraction
from math import isqrt
import argparse
import csv
import gzip
import hashlib
import json

from certify_commands import ROOT, S, certify, radius, require, squared_distance


def check(folder):
    manifest = (folder/'sha256.txt').read_text()
    capsule = 'qnx/capsule.patch' in manifest
    require(capsule != ('qnx/cycle.patch' in manifest), 'expected exactly one whole-cycle policy')
    for line in manifest.splitlines():
        digest, name = line.split()
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest, name)
    require((folder/'requests.txt').read_bytes()==(ROOT/'evidence/commands/requests.txt').read_bytes(),
            'different request stream')
    arm, actuator = map(json.loads,(folder/'after.txt').read_text().splitlines()[:2])
    require(arm['frames']==12000 and actuator['watchdog_trips']==0 and
            actuator['reason']=='INPUT_TIMEOUT', 'incomplete capture')
    with (ROOT/'cardiac/naghavi.csv').open() as f:
        volumes = [Fraction(r['v_lv']) for r in csv.DictReader(f)]
    lo = (radius(min(volumes))-radius(75)).lo
    hi = (radius(max(volumes))-radius(75)).hi
    require(hi-lo < S*56999//10000, 'cycle too wide')
    if capsule:
        require(-2976*S//1000 <= lo <= hi <= 2717*S//1000, 'capsule excludes part of motion')
    result = dict(excursion_upper_mm=(hi-lo)/S)
    for name in ('control','prediction'):
        data = certify(folder, name, volumes)
        with gzip.open(folder/(name+'.jsonl.gz'),'rt') as stream:
            for group in data['results']:
                lower, corrections = [], []
                for _ in range(3000):
                    row = json.loads(next(stream), parse_float=Fraction)
                    if row['actuator']=='RUN':
                        d = squared_distance(tuple(row['safe_joints']),lo,hi)
                        require(d.lo >= 36*S, ('whole-cycle failure',row['frames']))
                        lower.append(d.lo)
                        corrections.append(row['corr_mm'])
                group['cycle_clearance_lower_mm'] = (isqrt(min(lower))//10**6-4000000)/1e6
                group['mean_reported_correction_mm'] = round(float(sum(corrections)/len(corrections)),4)
        result[name] = data
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'evidence/cycle')
    args = parser.parse_args()
    result = check(args.folder)
    if args.folder in (ROOT/'evidence/cycle', ROOT/'evidence/capsule'):
        require(result==json.loads((args.folder/'cycle.json').read_text()), 'result drift')
    print(json.dumps(result, indent=2))
