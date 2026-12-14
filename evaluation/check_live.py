"""Reconstruct a complete Studio preflight from its raw records, offline."""
import json
from pathlib import Path
import sys
from leases import F, ROOT, S, interval, lower, require, sha
from live_peer import packet

MODES = ('FREEZE','STALL','CRASH','SILENCE','OFF_MODEL','MALFORMED','DUPLICATE','DISCONNECT')
REASONS = ('LEASE_EXPIRED','LEASE_EXPIRED','PROCESS_EXIT','INPUT_TIMEOUT',
           'LEASE_DENIED','BAD_FRAME','TIME_DISCONTINUITY','DISCONNECT')


def check(folder):
    files = ('peer.jsonl','studio.jsonl','session.log','authorization.json','sha256.txt',
             'instrumented.txt','revision.txt','uname.txt','guest.txt')
    hashes = {name: sha(folder/name) for name in files}
    for line in (folder/'sha256.txt').read_text().splitlines():
        digest, name = line.split()
        require(sha(ROOT/name)==digest, name)
    auth = json.loads((folder/'authorization.json').read_text())
    require(auth['state']=='ESTOP' and auth['reason']=='SUPERVISOR_BOOT'
            and auth['watchdog_trips']==0 and auth['prio']=='63f','preflight')
    guest = (folder/'session.log').read_text()
    require(guest.count('EVT WATCHDOG_TIMEOUT')==2 and guest.count('EVT EXIT_DETECTED')==3
            and 'CONTROLLER_FAILURE' not in guest, 'unplanned exit or watchdog')
    rows = iter(map(json.loads,(folder/'peer.jsonl').read_text().splitlines()))
    def take(tag):
        row = next(rows,None)
        require(row and row['event']==tag,tag)
        return row

    seq = prev = 0
    margins = []
    def frame(r,phase,index):
        nonlocal seq,prev
        seq += 1
        t,h = r['accepted_us'],r['valid_until_us']-r['accepted_us']
        require(r['os']=='QNX 8.0' and r['policy']=='replay-v1' and r['phase']==phase
                and r['lease_seq']==seq and r['actuator']==('ESTOP' if index<2 else 'RUN')
                and prev<t<=r['grant_us']<t+h-8000 and 8000<h<=60000 and h%1000==0,'grant')
        prev = t
        u = interval('heart',2,phase,0)[0]/S
        require(max(abs(a-b) for a,b in zip(r['meas_vessel'],(-11-.8*u,0,10+.6*u),strict=True))<=1e-6,'center')
        q = tuple(F(str(x)) for x in r['safe_joints'])
        require(len(q)==3 and q[0]**2+q[1]**2<=78**2 and -14<=q[2]<=22,'joints')
        margins.append(lower(q,'heart',2,phase,h))
        require(margins[-1]>=2010000 and (h==60000 or lower(q,'heart',2,phase,h+1000)<2010002),'geometry')
        return r

    def stream(start,n,limiting=False):
        for j in range(n):
            x = take('frame')
            require(x['packet']==packet(start+j,limiting).hex() and
                    x['host_send_ns']<=x['host_reply_ns'],'input')
            r = frame(x['reply'],2*(start+j)%100,j)
        return r

    pid = auth['controller_pid']
    results = []
    for k,mode in enumerate(MODES):
        require(take('begin')['mode']==mode,mode)
        r = stream(100*k,4,k<3)
        before = take('armed')
        l = before['lease']
        require((l['model'],l['rate'],l['reaction_us'],l['brake_us'])==('heart-v1',2,5000,3000),'model')
        t,end = r['accepted_us'],r['valid_until_us']
        require(before['pid']==pid==l['pid'] and l['seq']==seq and before['actuator']=='RUN'
                and l['accepted_us']==t and l['valid_until_us']==end
                and l['deadline_us']==min(end-8000,l['heartbeat_us']+30000),'authority')
        if k<3:
            inj = take('inject')
            require(inj['ok'] and inj['mode']==('SIGSTOP','STALL','SIGKILL')[k],'fault')
        if mode=='OFF_MODEL':
            denied = take('denied')
            require(denied['packet']==packet(k*100+4,offset=.1).hex() and
                    denied['reply']['lease_seq']==0 and denied['reply']['actuator']=='ESTOP','denial')
        after = take('withdrawn')
        stop = after['lease']
        at,limit = stop['stop_us'],stop['stop_limit_us']
        require(after['actuator']=='ESTOP' and stop['stop_seq']==seq and stop['stop_pid']==pid
                and stop['reason']==REASONS[k] and r['grant_us']<=at<=end-3000
                and l['deadline_us']<=limit<=end-8000 and at<=limit+5000,mode)
        if k<3:
            require(pid!=after['pid']>0 and after['fault']['ready_ms']>0
                    and t<=round(inj['t_inject_mono_ms']*1000)<=at,'restart')
            if k<2:
                require(end-8000==limit<=at, 'geometric withdrawal')
            seq = 0
        else:
            require(after['pid']==pid,'unexpected restart')
        results.append(dict(mode=mode,reason=stop['reason'],pid=pid,seq=stop['stop_seq'],
                            age_us=at-t,horizon_us=end-t,deadline_delta_us=at-limit))
        pid = after['pid']
        stream(k*100+4+int(mode=='OFF_MODEL'),63)
        recover = take('recovered')
        require(recover['pid']==pid and recover['actuator']=='RUN' and recover['lease']['seq']==seq
                and recover['watchdog_trips']==min(k+1,2),'recovery')
    take('complete')
    require(next(rows,None) is None,'extra rows')
    studio = (folder/'studio.jsonl').read_text().splitlines()
    require(len(studio)==100,'Studio cycle')
    for j,line in enumerate(studio):
        frame(json.loads(line),(j+1)%100,j)
    return dict(revision=(folder/'revision.txt').read_text().strip(),sha256=hashes,
                commands=len(margins),min_horizon_clearance_mm=min(margins)/1e6,
                withdrawals=results,scope='QEMU simulated authority only. Assumed 5 ms reaction and 3 ms braking.')


if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1])), indent=2))
