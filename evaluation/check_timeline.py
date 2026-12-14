"""Match command replies to QNX monotonic trace markers and bound the modeled hold."""
from pathlib import Path
from fractions import Fraction
from math import isqrt
import argparse
import csv
import hashlib
import json
import re

from certify_commands import ROOT, S, radius, require, squared_distance, tip, knot_distance


def trial(folder, mode, volumes):
    records = [json.loads(line, parse_float=Fraction) for line in
               (folder/(mode+'.jsonl')).read_text().splitlines()]
    events = {r['event']:r for r in records if r['event'] != 'reply'}
    replies = [r for r in records if r['event']=='reply']
    before, stopped, after = (events[k] for k in ('before','stopped','after'))
    old, new = before['pid'], after['pid']
    require(events['trial']['mode']==mode and old != new == stopped['pid'], 'pid')
    require(before['actuator']==after['actuator']=='RUN' and stopped['actuator']=='ESTOP', 'states')
    require(before['watchdog_trips']+1==stopped['watchdog_trips']==after['watchdog_trips'], 'trips')
    require(len(replies)==67 and [r['actuator'] for r in replies[4:]] ==
            ['ESTOP']*2+['RUN']*61 and replies[3]['actuator']=='RUN', 'recovery')
    for i,r in enumerate(replies):
        require(r['phase']==2*i%100 and r['os']=='QNX 8.0' and r['balloon_safe_atm']==0
                and r['fixture']==r['predict']==1 and r['breach']==0, i)
    trace = (folder/(mode+'.txt')).read_text().splitlines()
    def markers(tag, pid):
        pattern = rf'^{tag} pid={pid} (?:frame=(\d+) )?.*?mono_ms=(\d+\.\d+)$'
        return [(int(m[1] or 0), round(Fraction(m[2])*1000)) for line in trace
                if (m:=re.match(pattern,line))]
    inject = round(events['inject']['t_inject_mono_ms']*1000)
    accepted = markers('SG_ACCEPT',old)
    require(accepted, 'no accepted frame')
    frame, accept = accepted[-1]
    require(frame==replies[3]['frames'] and accept<=inject, 'last frame')
    stops = [t for _,t in markers('SG_STOP',old) if t>inject]
    require(stops, 'no stop')
    stop = min(stops)
    require(any(inject<=t<=stop for _,t in markers('SURGGATE_WD_TRIP',old)), 'watchdog')
    stalls = markers('SG_STALL',old)
    require(len(stalls)==int(mode=='STALL'), 'missing or unexpected stall marker')
    start = stalls[0][1] if stalls else inject
    ticks = sum(start<t<stop for _,t in markers('SG_PROBE',old))
    if mode=='STALL':
        require(inject<=start<stop and ticks>0, 'no observer progress during stall')
    sustained = markers('SG_ACCEPT',new)
    require([i for i,_ in sustained]==list(range(3,64)), 'missing recovery markers')
    span = sustained[-1][1]-sustained[0][1]
    require(span>=500000, 'less than 500 ms observed')
    # Assume phase advances at 2x from acceptance. Extend for timestamp rounding.
    row = replies[3]
    q = tuple(row['safe_joints'])
    for axis, value in zip(tip(q), row['safe_tip'], strict=True):
        delta = axis-value
        require(max(abs(delta.lo), abs(delta.hi)) <= S//10**6, 'tip mismatch')
    phase = row['phase']
    shift = radius(volumes[phase])-radius(75)
    for measured, ideal in zip(row['meas_vessel'], (-11-(4*shift).divide(5),0,10+(3*shift).divide(5)), strict=True):
        if ideal == 0:
            require(measured==0,'center y')
        else:
            diff = ideal-measured
            require(max(abs(diff.lo),abs(diff.hi)) <= S//10**5,'center mismatch')
    age = stop-accept
    n, rem = divmod(2*(age+1),10000)
    v = [volumes[(phase+j)%100] for j in range(n+1)]
    v.append(v[-1]+Fraction(rem,10000)*(volumes[(phase+n+1)%100]-v[-1]))
    d = squared_distance(q,(radius(min(v))-radius(75)).lo,(radius(max(v))-radius(75)).hi)
    # Use an earlier instant to exhibit a violation despite timestamp rounding.
    n, rem = divmod(2*(age-1),10000)
    volume = volumes[(phase+n)%100]
    volume += Fraction(rem,10000)*(volumes[(phase+n+1)%100]-volume)
    upper = knot_distance(q,volume).hi
    return dict(mode=mode, pid=old, frame=frame, replacement_pid=new,
                accept_us=accept, inject_us=inject, stop_us=stop, age_us=age,
                injection_to_stop_us=stop-inject, observer_ticks=ticks,
                rearmed_span_us=span, subsequent_run_replies=60,
                endpoint_upper_at_age_minus_1us_mm=((isqrt(upper-1)//10**6+1)-4000000)/1e6,
                modeled_clearance_lower_mm=(isqrt(max(0,d.lo))//10**6-4000000)/1e6)


def check(folder):
    for line in (folder/'sha256.txt').read_text().splitlines():
        digest, name = line.split()
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest, name)
    with (ROOT/'cardiac/naghavi.csv').open() as f:
        volumes = [Fraction(r['v_lv']) for r in csv.DictReader(f)]
    return [trial(folder, m, volumes) for m in ('STALL','FREEZE')]


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'evidence/timeline')
    args = parser.parse_args()
    result = check(args.folder)
    if args.folder in (ROOT/'evidence/timeline', ROOT/'evidence/timeline/cycle') and (args.folder/'timeline.json').exists():
        require(result==json.loads((args.folder/'timeline.json').read_text()),'drift')
    print(json.dumps(result,indent=2))
