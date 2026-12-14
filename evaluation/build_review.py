"""Build a self-contained review page only from reconstructed captures."""
import argparse
import json
from pathlib import Path

import age
import check_live
from leases import ROOT, require


def checked(folder, checker, filename):
    data = checker(folder)
    require(data == json.loads((folder / filename).read_text()), str(folder))
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    runs = [checked(age.BASE / name, age.report, 'report.json')
            for name in ('first', 'second')]
    live = [checked(ROOT / 'evidence/live' / name, check_live.check, 'live-report.json')
            for name in ('release', 'repeat')]
    require(len({r['binary'] for r in runs}) == 1, 'unmatched QNX binaries')
    for group, revision in [(runs, '34a33c2'), (live, 'e33ef0f')]:
        require(all(r['revision'].startswith(revision) for r in group), 'capture revision')
    data = json.dumps(dict(runs=runs, live=live), separators=(',', ':')).replace('<', r'\u003c')
    page = Path(__file__).with_name('review-template.html').read_text().replace('__DATA__', data)
    dest = ROOT / 'pages/index.html'
    if args.check:
        require(dest.read_text() == page, 'regenerate pages/index.html')
    else:
        dest.write_text(page)


if __name__ == '__main__':
    main()
