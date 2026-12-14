"""Generate a self-contained decision exercise from verified QNX recordings."""
import argparse
import gzip
import json
from statistics import mean
from audit_horizon import audit, ROOT, require
from check_sweep import explorer
from check_cycle import check as cycle_check
from check_timeline import check as timeline_check


def load(path):
    return json.loads((ROOT/path).read_text())


def lab_data():
    commands = ROOT/'evidence/commands'
    horizon = load('evidence/review/horizon.json')
    require(audit(commands)==horizon==audit(commands/'repeat'), 'horizon drift')
    cycle = cycle_check(ROOT/'evidence/cycle')
    require(load('evidence/cycle/cycle.json')==cycle,'cycle drift')
    traces = []
    for sub in ('', 'cycle'):
        folder = ROOT/'evidence/timeline'/sub
        trace = timeline_check(folder)
        require(trace==json.loads((folder/'timeline.json').read_text()),'timeline drift')
        traces.append(trace)
    for name,groups in horizon.items():
        with gzip.open(commands/(name+'.jsonl.gz'),'rt') as f:
            for group in groups:
                rows = [json.loads(next(f)) for _ in range(3000)]
                row = rows[group['witness_frame_zero_based']]
                group['joints'] = row['safe_joints']
                group['guest'] = row['frames']
                group['mean'] = round(mean(r['corr_mm'] for r in rows if r['actuator']=='RUN'),3)
    capsule = cycle_check(ROOT/'evidence/capsule')
    require(load('evidence/capsule/cycle.json')==capsule,'capsule drift')
    return dict(sweep=explorer(),capsule=capsule['prediction']['results'],h=horizon, traces=traces, cycle=cycle['prediction']['results'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    html = (ROOT/'evaluation/hold-template.html').read_text().replace('__DATA__',json.dumps(lab_data()))
    out = ROOT/'docs/hold-lab.html'
    if args.check:
        require(out.read_text()==html,'regenerate hold-lab.html')
    else:
        out.write_text(html)
