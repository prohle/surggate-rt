"""Describe headroom only for observed geometric withdrawals, after independent replay."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'evaluation'))
from check_live import check
from compare import report

samples=[]
for name in ('release','repeat'):
    r=check(ROOT/'evidence/live'/name)
    rows=[x for x in r['withdrawals'] if x['reason']=='LEASE_EXPIRED']
    if len(rows)!=2:
        raise ValueError('missing live expiry')
    samples.extend(rows)
    print('LIVE',name,r['commands'],'checked commands, minimum modeled clearance (mm)',
          r['min_horizon_clearance_mm'])
for name in ('first','second'):
    r=report(ROOT/'evidence/compare'/name)
    samples.extend(x for x in r['cases'] if x['outcome']=='lease')
    print('BENCHMARK',name,len(r['cases']),'checked scenarios')
if len(samples)!=8:
    raise ValueError('incomplete withdrawals')
headroom=[r['horizon_us']-r['age_us']-3000 for r in samples]
if min(headroom)<0:
    raise ValueError('outside modeled horizon')
print('OBSERVED',len(samples),'geometric withdrawals, minimum unused time (us)',
      min(headroom),'after assumed braking. No worst-case guarantee.')
