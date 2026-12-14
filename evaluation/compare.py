"""Offline verification of the isolated 30 ms / 20 ms / geometric comparison."""
import json
from math import isqrt
from pathlib import Path
import sys
from leases import ARCHIVE, F, ROOT, S, interval, knot_distance, lower, require, sha

PLAN = ROOT/'qnx/compare/plan.txt'


def period(lines, rule, fault, offset, recovery):
    window = 20000 if rule=='short' else 30000
    start, flag, pid = lines.pop(0).split()
    require(start=='START' and int(flag)==recovery and int(pid)>0,'controller')
    deadline = 0
    clock = 0
    pulses = []
    injected = None
    commands = []
    while lines:
        tag,*v = lines.pop(0).split()
        if tag=='CMD':
            seq,phase,accept,grant,expiry,run = map(int,v[:6])
            require(seq==len(commands)+1 and run==int(seq>=3),'sequence or rearm')
            require(clock<accept<=grant<expiry-8000 and (not deadline or grant<deadline),'late grant')
            expect = 2*seq%100 if recovery else 10 if seq==5 else 2*(seq-1)
            q = tuple(map(F,v[6:9]))
            target = (30,0,0) if recovery or fault=='gap' else ARCHIVE[seq-1]
            require(phase==expect and all(abs(float(a)-b)<1e-10 for a,b in zip(q,target,strict=True)),'joint vector')
            u = interval('heart',2,phase,0)[0]/S
            require(all(abs(float(a)-b)<=1e-6 for a,b in zip(v[9:],(-11-.8*u,0,10+.6*u),strict=True)),'center')
            h = expiry-accept
            require(8000<h<=60000 and h%1000==0 and lower(q,'heart',2,phase,h)>=2010000,'envelope')
            require(h==60000 or lower(q,'heart',2,phase,h+1000)<2010002,'early horizon')
            commands.append((accept,grant,h,q))
            clock = grant
        elif tag in ('INJECT','HB'):
            now, = map(int,v)
            require(not recovery and len(commands)==4 and clock<=now<deadline,'heartbeat')
            if tag=='INJECT':
                require(injected is None and now>=accept+offset,'injection')
                injected = now
            else:
                require((fault=='silence' and injected) or (fault=='freeze' and not injected),'unexpected heartbeat')
            pulses.append(now)
            clock = now
        elif tag=='STOP':
            reason,at,limit,probes = v
            at = int(at)
            require(clock<=at<=deadline+5000 and int(limit)==deadline and probes=='0','stop timing')
            require(lines.pop(0)==f'EXIT {pid} -1 9','child cleanup')
            if recovery:
                require(reason=='complete' and len(commands)==63 and grant-commands[2][1]>=500000,'recovery')
                return int(pid)
            require(injected and len(commands) in (4,5),'missing injection')
            gap = fault=='gap'
            t,_,h,q = commands[3]
            require(h==(60000 if gap else 34000),'limiting horizon')
            renew = gap and rule!='short'
            require(len(commands)==4+renew,'unexpected renewal')
            end = renew or (fault=='silence' and rule!='lease')
            expected = 'test_end' if end else 'lease' if rule=='lease' else 'heartbeat'
            require(reason==expected and (end or at>=deadline),'cause')
            age = (grant if renew else at)-t
            require(0<age<100000,'command age')
            data = dict(policy=rule,scenario=fault,pid=int(pid),age_us=age,horizon_us=h,
                        outcome='renewed' if renew else 'still_authorized' if end else reason,
                        injected_us=injected-t,beats_us=[x-t for x in pulses])
            if fault=='silence':
                require(len(pulses)>=3 and at-pulses[-1]<window,'fresh pulse required')
                if end:
                    require(age>=45000 and pulses[-1]-t>=45000,'observation window')
            if gap:
                require(age>=24000 if renew else age<24000,'gap boundary')
            if rule=='lease':
                require(age+3000<=h and lower(q,'heart',2,6,age+3001)>=2010000,'lease budget')
            if not gap:
                # Witness while command four is still active. Avoid rounding at withdrawal.
                witness = min(age-1,40000)
                v = interval('heart',2,6,witness)[2]
                upper = ((isqrt(knot_distance(q,v).hi)+1)//10**6+1)/1e6-4
                data.update(witness_us=witness,upper_mm=round(upper,6))
                if fault=='silence' and end:
                    require(upper<2,'missing breach witness')
            return data
        else:
            raise ValueError(tag)
        deadline = min(clock+window,expiry-8000) if rule=='lease' else clock+window
    raise ValueError('missing stop')


def report(folder):
    require(' 8.0' in (folder/'uname.txt').read_text(),'QNX identity')
    require((folder/'cases.txt').read_bytes()==PLAN.read_bytes(),'test plan')
    sources = dict(row.split()[::-1] for row in (folder/'sources.txt').read_text().splitlines())
    required = ['qnx/compare/'+n for n in ('plan.txt','rules.patch','run.sh')]
    required += ['qnx/lease/'+n for n in ('controller.c','supervisor.c','geometry.h','runtime.h','fixture.py','guest.sh')]
    required += ['qnx/src/surggate_rt.c','cardiac/naghavi.csv','evidence/timeline/FREEZE.jsonl']
    require(sources=={n:sha(ROOT/n) for n in required},'source change')
    lines = (folder/'events.txt').read_text().splitlines()
    results = []
    for i,plan in enumerate(PLAN.read_text().splitlines(),1):
        rule,_,_,_,fault,offset,_ = plan.split()
        require(lines.pop(0)==f'CASE {i}' and lines.pop(0)=='CONFIG '+plan.replace('replay heart','replay-v1 heart-v1'),'configuration')
        data = period(lines,rule,fault,int(offset),False)
        data['replacement'] = period(lines,rule,fault,int(offset),True)
        require(data['replacement']!=data['pid'] and lines.pop(0)=='RESULT 0','restart')
        results.append(data)
    require(len(results)==9 and not lines,'case coverage')
    return dict(revision=(folder/'revision.txt').read_text().strip(),cases=results,
                hashes={n:sha(folder/n) for n in ('events.txt','sources.txt','inputs.txt','cases.txt','uname.txt')},
                scope='Simulated QNX authority only. 5 ms reaction and 3 ms stopping assumed.')


if __name__=='__main__':
    try:
        print(json.dumps(report(Path(sys.argv[1])),indent=2))
    except (IndexError,ValueError,OSError) as error:
        raise SystemExit(f'INCONCLUSIVE: {error}') from error
