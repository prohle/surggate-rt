"""Generate an offline challenge directly from checked benchmark logs."""
import json
import sys
from compare import ROOT, report, require

data = []
for name in ('first','second'):
    folder = ROOT/'evidence/compare'/name
    run = report(folder)
    require(run==json.loads((folder/'report.json').read_text()),'report mismatch')
    data.append(run)
require(data[0]['revision']==data[1]['revision'],'different revisions')
template = (ROOT/'evaluation/challenge-template.html').read_text()
html = template.replace('__DATA__',json.dumps(data,separators=(',',':')).replace('<','\\u003c'))
dest = ROOT/'docs/challenge.html'
if '--check' in sys.argv:
    require(dest.read_text()==html,'regenerate challenge')
elif '--verify' in sys.argv:
    from pathlib import Path
    require(data==json.loads(Path(sys.argv[-1]).read_text()),'export mismatch')
else:
    dest.write_text(html)
