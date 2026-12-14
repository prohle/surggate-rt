"""Tie the pose explorer to two complete QNX captures and their rearm sequences."""
import gzip
import hashlib
import json
from math import dist
from pose_sweep import ROOT, compare, require, tip


def decisions(folder, change):
    manifest = (folder/'sha256.txt').read_text()
    require('qnx/'+change+'.patch' in manifest, 'wrong build')
    for line in manifest.splitlines():
        digest, name = line.split()
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name)
    arm, actuator = map(json.loads,(folder/'after.txt').read_text().splitlines()[:2])
    require(arm['frames']==1155 and actuator['watchdog_trips']==0 and
            actuator['state']=='ESTOP' and actuator['reason']=='INPUT_TIMEOUT', 'incomplete trial')
    good = failures = 0
    result = []
    with gzip.open(folder/'poses.jsonl.gz','rt') as stream:
        for i,line in enumerate(stream):
            r = json.loads(line)
            good = 0 if r['breach'] else good+1
            failures += r['breach']
            require((good>=3)==(r['actuator']=='RUN'), ('rearm',i))
            for key in ('','safe_'):
                joints = r[key+'joints'] if key else r['cmd_joints']
                xyz = [v.lo/10**24 for v in tip(tuple(joints))]
                require(dist(xyz,r[key+'tip'])<1e-6,('tip',i))
            correction = dist(r['tip'],r['safe_tip'])
            require(abs(correction-r['corr_mm'])<=.005001, ('correction',i))
            if i>=3:
                value = round(correction,3) if good>=3 else ('Post-check' if r['breach'] else 'Rearming')
                result.append([r['frames'],*r['cmd_joints'],value])
    require(failures==arm['breaches'],'post-check count')
    return result, failures


def explorer():
    folder = ROOT/'evidence/sweep'
    summary = compare(folder)
    require(summary==json.loads((folder/'comparison.json').read_text()),'comparison drift')
    a,fa = decisions(folder/'sphere','cycle')
    b,fb = decisions(folder/'capsule','capsule')
    paired=[]
    for x,y in zip(a,b,strict=True):
        require(x[:4]==y[:4],'unmatched frame')
        paired.append([*x,y[-1]])
    return dict(rows=paired,summary=summary,failures=[fa,fb])


if __name__=='__main__':
    print(json.dumps(explorer()['summary'],indent=2))
