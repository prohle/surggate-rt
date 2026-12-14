"""Reconstruct the fixed command-age comparison using independent interval arithmetic."""
from math import isqrt
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from leases import ARCHIVE, F, ROOT, S, interval, knot_distance, lower, require, sha

BASE = ROOT/'evidence/age'
PLAN = ROOT/'qnx/age/plan.txt'
FIXED = {'age26':26000,'age44':44000}


def period(lines,rule,pose,recovery):
    start,flag,pid = next(lines).split()
    require((start,flag)==('START',str(int(recovery))) and int(pid)>0,'controller')
    due = prev = 0
    cmds,beats = [],[]
    for line in lines:
        tag,*v = line.split()
        if tag=='CMD':
            seq,phase,t,g,end,run = map(int,v[:6])
            require(seq==len(cmds)+1 and run==int(seq>=3) and
                    prev<t<=g<end-8000 and (not due or g<due),'command order')
            require(phase==(2*seq%100 if recovery else 14 if seq==5 else 2*seq-2),'phase')
            q=tuple(map(F,v[6:9]))
            target=(30,0,0) if recovery or seq==5 or (seq==4 and pose=='far') else ARCHIVE[seq-1]
            require(all(abs(float(a)-b)<1e-10 for a,b in zip(q,target,strict=True)),'joints')
            u=interval('heart',2,phase,0)[0]/S
            require(all(abs(float(a)-b)<=1e-6 for a,b in zip(v[9:],(-11-.8*u,0,10+.6*u),strict=True)),'center')
            h=end-t
            require(8000<h<=60000 and h%1000==0 and lower(q,'heart',2,phase,h)>=2010000,'clearance')
            require(h==60000 or lower(q,'heart',2,phase,h+1000)<2010002,'maximal horizon')
            cap=FIXED.get(rule,h-8000)
            require(g<t+cap,'grant age')
            cmds.append((t,g,h,cap,q))
            prev=g
        elif tag in ('INJECT','HB'):
            now,=map(int,v)
            require(not recovery and len(cmds)==4 and tag==('HB' if beats else 'INJECT')
                    and prev<=now<due and now>=t+(len(beats)+1)*5000,'pulse schedule')
            beats.append(now-t)
            prev=now
        elif tag=='STOP':
            reason,stamp,limit,probes=v
            stamp=int(stamp)
            require(prev<=stamp<=due+5000 and int(limit)==due and probes=='0','stop budget')
            require(next(lines)==f'EXIT {pid} -1 9','retire')
            if recovery:
                require(reason=='complete' and len(cmds)==63 and g-cmds[2][1]>=500000,'recovery')
                return int(pid)
            require(len(cmds) in (4,5) and 4<=len(beats)<=7,'trial length')
            accepted,_,h,cap,q=cmds[3]
            renewed=len(cmds)==5
            require(h==(34000 if pose=='near' else 60000),'tested horizon')
            if renewed:
                require(reason=='renewed' and len(beats)==7 and t>=accepted+40000,'renewal')
                age=g-accepted
            else:
                require(reason==('lease' if rule=='lease' else 'age') and
                        stamp>=due==accepted+cap,'expiry')
                age=stamp-accepted
            require(age-beats[-1]<30000,'watchdog confound')
            result=dict(pose=pose,policy=rule,pid=int(pid),horizon_us=h,cap_us=cap,
                        beats_us=beats,age_us=age,outcome=reason)
            if age>40000 and pose=='near':
                v=interval('heart',2,6,40000)[2]
                upper=((isqrt(knot_distance(q,v).hi)+1)//10**6+1)/1e6-4
                require(upper<2,'unconfirmed margin miss')
                result['witness_at_40ms_upper_mm']=round(upper,6)
            if rule=='lease':
                require(age+3000<=h and lower(q,'heart',2,6,age+3001)>=2010000,'modeled halt')
            return result
        else:
            raise ValueError(tag)
        due=min(prev+30000,t+cap)
    raise ValueError('missing stop')


def report(folder):
    require(' 8.0' in (folder/'uname.txt').read_text(),'guest identity')
    require((folder/'cases.txt').read_bytes()==PLAN.read_bytes(),'test plan')
    sources=dict(row.split()[::-1] for row in (folder/'sources.txt').read_text().splitlines())
    required=['qnx/age/'+n for n in ('plan.txt','rules.patch','run.sh')]
    required+=['qnx/lease/'+n for n in ('controller.c','supervisor.c','geometry.h','runtime.h','fixture.py','guest.sh')]
    required+=['qnx/src/surggate_rt.c','cardiac/naghavi.csv','evidence/timeline/FREEZE.jsonl']
    require(sources=={n:sha(ROOT/n) for n in required},'source change')
    hashes=dict(row.split()[::-1] for row in (folder/'inputs.txt').read_text().splitlines())
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        for name in ('controller.c','supervisor.c'):
            (dest/name).write_bytes((ROOT/'qnx/lease'/name).read_bytes())
        subprocess.run(['patch','-s','--fuzz=0','-p0','-d',dest],
                       input=(ROOT/'qnx/age/rules.patch').read_bytes(),check=True)
        subprocess.run([sys.executable,ROOT/'qnx/lease/fixture.py',dest],check=True)
        for name in ('controller.c','supervisor.c','data.h'):
            require(sha(dest/name)==hashes[name],name)
    require(sha(PLAN)==hashes['cases.txt'],'plan hash')
    if (folder/'sg').exists():
        require(sha(folder/'sg')==hashes['sg'],'binary hash')
    lines=iter((folder/'events.txt').read_text().splitlines())
    cases=[]
    for i,plan in enumerate(PLAN.read_text().splitlines(),1):
        rule,_,_,_,pose,_,_=plan.split()
        require(next(lines)==f'CASE {i}' and next(lines)=='CONFIG '+plan.replace('replay heart','replay-v1 heart-v1'),'configuration')
        row=period(lines,rule,pose,False)
        row['replacement']=period(lines,rule,pose,True)
        require(row['pid']!=row['replacement'] and next(lines)=='RESULT 0','restart')
        cases.append(row)
    require(len(cases)==6 and next(lines,None) is None,'case coverage')
    return dict(revision=(folder/'revision.txt').read_text().strip(),binary=hashes['sg'],
                events_sha256=sha(folder/'events.txt'),cases=cases,
                scope='Isolated QNX benchmark. 25 ms Studio input timeout excluded. Simulated motion only.')


if __name__=='__main__':
    try:
        print(json.dumps(report(Path(sys.argv[1])),indent=2))
    except (IndexError,StopIteration,ValueError,OSError) as error:
        raise SystemExit(f'INCONCLUSIVE: {error}') from error
