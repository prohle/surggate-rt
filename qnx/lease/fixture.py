"""Build the replay input from archived returned joints, never from reported tips."""
import csv,json,random,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
out=Path(sys.argv[1])
rows=[r for r in map(json.loads,(root/'evidence/timeline/FREEZE.jsonl').read_text().splitlines()) if r['event']=='reply'][:4]
assert [r['phase'] for r in rows]==[0,2,4,6] and rows[-1]['frames']==67
v=[r['v_lv'] for r in csv.DictReader((root/'cardiac/naghavi.csv').open())]
assert len(v)==100
(out/'data.h').write_text('static const double volume[100]={'+','.join(v)+'};\nstatic const double replay[4][3]={'+','.join('{'+','.join(map(str,r['safe_joints']))+'}' for r in rows)+'};\n')
rng=random.Random(20261215)
cases=['fixed replay heart 2 freeze 11000 0','lease replay heart 2 freeze 11000 0']
for load in (0,1):
    for i,f in enumerate('freeze stall crash silence malformed disconnect replay offmodel'.split()):
        provider='linear' if (i+load)%3==1 else 'heart'
        policy='replay' if i<4 else ('sphere' if i%2 else 'capsule')
        if provider=='linear':policy='replay'
        delay=rng.randrange(1000,23000)
        cases.append(f'lease {policy} {provider} {1+(i+load)%2} {f} {delay} {load}')
cases+=['lease replay heart 2 freeze 24000 0','lease replay heart 2 freeze 26000 1']
(out/'cases.txt').write_text('\n'.join(cases)+'\n')
