"""Build a self-contained, read-only lab from the two published QNX records."""
import argparse
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'trace-lab.html'


def read_run(folder):
    lines = (folder / 'trace.txt').read_text().splitlines()
    events = []
    for line in lines:
        raw = re.search(r'STR:"([^"]+)"', line).group(1)
        if 'mono_ms=' not in raw:
            continue
        fields = dict(re.findall(r'(\w+)=([\w.]+)', raw))
        events.append(dict(raw=raw, fields=fields, time=round(float(fields['mono_ms'])*1000)))
    trial = ast.literal_eval((folder / 'trace-trial.txt').read_text())
    run, freeze, trip, stop, restart, first, rearm = events
    if not (run['fields']['pid'] == trip['fields']['pid'] == str(trial['old_pid'])
            and first['fields']['pid'] == rearm['fields']['pid'] == str(trial['new_pid'])
            and stop['time'] - freeze['time'] == round(trial['estop_ms']*1000)
            and all(a['time'] < b['time'] for a, b in zip(events, events[1:]))):
        raise ValueError(f'Trace and trial disagree in {folder}')
    trials = [json.loads(line) for line in (folder / 'trials.jsonl').read_text().splitlines()]
    return dict(events=events, trials=trials, revision=(folder/'revision.txt').read_text().strip())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    folder = ROOT / 'evidence' / 'qnx'
    runs = [read_run(folder), read_run(folder / 'fresh-image')]
    template = Path(__file__).with_name('trace-template.html').read_text()
    html = template.replace('/*RECORDS*/', json.dumps(runs).replace('<', r'\u003c'))
    if args.check:
        if OUT.read_text() != html:
            raise SystemExit('Rebuild docs/trace-lab.html with python3 evaluation/build_trace_viewer.py')
    else:
        OUT.write_text(html)


if __name__ == '__main__':
    main()
