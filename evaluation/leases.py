"""Rebuild an engineering report from QNX guest logs. No guest or network needed."""
import argparse,csv,json,hashlib,subprocess,tempfile,sys
from fractions import Fraction as F
from functools import lru_cache
from math import isqrt
from pathlib import Path
from certify_commands import S, ROOT, radius, knot_distance, squared_distance, require, tip

BASE=ROOT/'evidence/leases'
VOL=[F(r['v_lv']) for r in csv.DictReader((ROOT/'cardiac/naghavi.csv').open())]
ARCHIVE=[r['safe_joints'] for r in map(json.loads,(ROOT/'evidence/timeline/FREEZE.jsonl').read_text().splitlines()) if r['event']=='reply'][:4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

@lru_cache(None)
def interval(path,rate,phase,us):
    if path=='linear':
        u=F(1)-F(15*phase,1000)
        d=F(40*rate*us,1000000)
        return int((u-d)*S),int((u+d)*S),None
    n,r=divmod(us*rate,10000)
    v=[VOL[(phase+j)%100] for j in range(n+1)]
    v.append(v[-1]+F(r,10000)*(VOL[(phase+n+1)%100]-v[-1]))
    return (radius(min(v))-radius(75)).lo,(radius(max(v))-radius(75)).hi,v[-1]

@lru_cache(None)
def lower(q,path,rate,phase,us):
    a,b,_=interval(path,rate,phase,us)
    return isqrt(max(0,squared_distance(q,a,b).lo))//10**6-4000000

def trial(lines,plan,number):
    rule,policy,path,rate,fault,offset,loaded=plan.split()
    rate=int(rate)
    require(lines[0]==f'CONFIG {rule} {policy}-v1 {path}-v1 {rate} {fault} {offset} {loaded}','config')
    problems=[]
    def check(cond,msg):
        if not cond and msg not in problems:problems.append(msg)
    periods=[]
    deadline=0
    for line in lines[1:]:
        tag,*a=line.split()
        if tag=='START':
            require(int(a[0])==len(periods) and (not periods or 'stop' in periods[-1]),'order')
            p=dict(pid=int(a[1]),commands=[],beats=[])
            periods.append(p)
            cmds=p['commands']
            last=0
        elif tag=='CMD':
            require('stop' not in p and 'inject' not in p,'unexpected renewal')
            seq,phase,t,grant,expires,run=map(int,a[:6])
            q=tuple(map(F,a[6:9])); center=list(map(float,a[9:]))
            require(0<=phase<100 and 0<t<=grant<expires<=t+60000,'interval')
            check(seq==len(cmds)+1 and run==int(seq>=3),'sequence / rearm')
            check(phase==(2*seq%100 if len(periods)==2 else 2*(seq-1)),'phase')
            check(len(q)==3 and q[0]**2+q[1]**2<=78**2 and -14<=q[2]<=22,'joint range')
            if policy=='replay' and len(periods)==1:
                check(all(abs(x-y)<1e-10 for x,y in zip(map(float,q),ARCHIVE[seq-1],strict=True)),'replay mismatch')
            u=interval(path,rate,phase,0)[0]/S
            check(max(abs(x-y) for x,y in zip(center,(-11-.8*u,0,10+.6*u),strict=True))<=1e-6,'off model')
            check(t>last and (not cmds or grant<deadline),'expired before renewal')
            last=t
            h=expires-t
            check(h%1000==0 and grant<expires-8000,'invalid lease')
            margin=lower(q,path,rate,phase,h)
            check(margin>=2010000,'unverified envelope')
            if h<60000:check(lower(q,path,rate,phase,h+1000)<2010002,'wrong horizon')
            if policy=='capsule':
                check(squared_distance(q,-2976*S//1000,2717*S//1000).lo>=F(61,10)**2*S,'capsule')
            if policy=='sphere':check(lower(q,path,rate,phase,0)>=7700000,'sphere')
            deadline=min(grant+30000,expires-8000) if rule=='lease' else grant+30000
            cmds.append(dict(sequence=seq,phase=phase,accepted=t,received=grant,valid_until=expires,
                             state='RUN' if run else 'HOLD',joints=a[6:9],lower_um=margin//1000))
        elif tag in ('INJECT','HB'):
            now=int(a[0])
            check(cmds and grant<=now<deadline,'late heartbeat')
            check(not p['beats'] or now>=p['beats'][-1],'heartbeat order')
            if tag=='INJECT':
                check('inject' not in p and now>=t+int(offset),'injection timing')
                p['inject']=now
            p['beats'].append(now)
            deadline=min(now+30000,expires-8000) if rule=='lease' else now+30000
        elif tag=='DENY':p['denied']=list(map(int,a))
        elif tag=='STOP':
            require('stop' not in p,'duplicate stop')
            stop,limit,probes=map(int,a[1:])
            p.update(stop=stop,reason=a[0],limit=limit,probes=probes)
            check(bool(cmds) and limit==deadline,'deadline mismatch')
            if not cmds:continue
            check(max([grant]+p['beats'])<=stop<=deadline+5000,'late revocation')
            if len(periods)==1:
                if a[0] in ('invalid','malformed','sequence'):
                    check('denied' in p and p['denied'][2]==p['pid'],'missing denial')
                if fault=='malformed':check(p.get('denied',[None])[0]==7,'malformed length')
                if fault=='replay':check(p.get('denied',[None,None])[1]==4,'wrong replay')
                check(len(cmds)==4,'missing limiting command')
                check('inject' in p or (fault=='freeze' and int(offset)>=24000 and a[0]=='lease'),'missing fault')
                expected={'crash':'disconnect','disconnect':'disconnect','malformed':'malformed','replay':'sequence','offmodel':'invalid'}
                check(a[0]==expected.get(fault,'heartbeat' if deadline==p['beats'][-1]+30000 else 'lease'),'wrong reason')
                if fault=='stall':check(probes>0,'missing observer')
                if a[0] in ('lease','heartbeat'):check(stop>=limit,'premature expiry')
                age=stop-t
                require(0<age<1000000,'unbounded stop')
                p.update(age=age,through_brake_mm=(lower(q,path,rate,phase,age+3001)-10000)/1e6)
                if rule=='lease':
                    check(stop+3000<=expires and p['through_brake_mm']>=2,'outside envelope')
                else:
                    v=interval(path,rate,phase,age-1)[2]
                    p['witness_upper_mm']=((isqrt(knot_distance(q,v).hi)+1)//10**6+1)/1e6-4
                    check(p['witness_upper_mm']<2,'baseline miss not observed')
            else:
                check(a[0]=='complete' and len(cmds)==63 and grant-cmds[2]['received']>=500000,'recovery interrupted')
        elif tag=='EXIT':
            if int(a[0])==p['pid']:p['exit']=list(map(int,a[1:]))
        elif tag=='RESULT':check(a==['0'],'guest failure')
        else:raise ValueError(tag)
    require(lines[-1].startswith('RESULT ') and len(periods)==2 and all('stop' in p for p in periods),'interrupted')
    check(periods[0]['pid']!=periods[1]['pid'],'PID unchanged')
    check(all('exit' in p for p in periods),'missing process exit')
    if fault=='crash':check(periods[0].get('exit')==[17,0],'crash exit')
    return dict(case=number,config=plan,periods=periods,failed=problems,
                decision=('INSUFFICIENT EVIDENCE' if 'missing denial' in problems and 'guest failure' not in problems
                          else 'HOLD' if problems or rule=='fixed' else 'RELEASE'))

def report(folder):
    plans=(folder/'cases.txt').read_text().splitlines()
    raw=(folder/'events.txt').read_text().split('CASE ')[1:]
    require('QNX ' in (folder/'uname.txt').read_text(),'guest identity')
    files={name:sha(folder/name) for name in ['events.txt','cases.txt','inputs.txt','sources.txt','guest.err','revision.txt','uname.txt']}
    hashes={k:v for v,k in (line.split() for line in (folder/'sources.txt').read_text().splitlines())}
    if folder.resolve()!=(BASE/'pilot').resolve():
        expected={str(f.relative_to(ROOT)) for f in (ROOT/'qnx/lease').iterdir()
                  if f.suffix in {'.c','.h','.py','.sh'}}
        expected.update(['qnx/src/surggate_rt.c','cardiac/naghavi.csv','evidence/timeline/FREEZE.jsonl'])
        require(set(hashes)==expected,'manifest file list')
        for k,v in hashes.items():require(sha(ROOT/k)==v,k)
        if (folder/'sg').exists():
            require(sha(folder/'sg')==(folder/'inputs.txt').read_text().split()[0],'guest binary')
    manifest=dict(line.split()[::-1] for line in (folder/'inputs.txt').read_text().splitlines())
    require(manifest['cases.txt']==files['cases.txt'],'campaign hash')
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([sys.executable,ROOT/'qnx/lease/fixture.py',d],check=True)
        for name in ('cases.txt','data.h'):
            require(sha(Path(d)/name)==manifest[name],name)
    require(len(plans)==20 and len(raw)<=len(plans),'campaign length')
    cases=[]
    for i,plan in enumerate(plans,1):
        try:
            lines=raw[i-1].splitlines()
            require(int(lines[0])==i,'case number')
            cases.append(trial(lines[1:],plan,i))
        except (IndexError,KeyError,ValueError,UnboundLocalError,ZeroDivisionError) as e:
            cases.append(dict(case=i,config=plan,decision='INSUFFICIENT EVIDENCE',failed=[str(e)]))
    for row in cases:
        cmds=row.get('periods',[{}])[0].get('commands',[])
        row['input_sha256']=hashlib.sha256(json.dumps([[c['phase'],c['joints']] for c in cmds]).encode()).hexdigest()
    if cases[0].get('periods') and cases[1].get('periods'):
        require(cases[0]['input_sha256']==cases[1]['input_sha256'],'unpaired commands')
    return dict(revision=(folder/'revision.txt').read_text().strip(),hashes=files,sources=hashes,
                binaries=(folder/'inputs.txt').read_text().splitlines(),cases=cases,
                assumptions='Guest monotonic microseconds. Fixed tip. 0.01 mm uncertainty. 5 ms reaction and 3 ms simulated braking. No physical or clinical validation.')
def bundle():
    data={name:report(BASE/name) for name in ('pilot','release','repeat')}
    return dict(schema='surggate-release-v1',runs=data,
                verifier=sha(Path(__file__)),units='guest monotonic microseconds, mm',
                prior='https://github.com/prohle/surggate-rt/tree/0e8f1d5119635488857cabbe1abd3d7ef01e81db/evidence/release-8c836e5')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--verify',type=Path)
    ap.add_argument('--run',type=Path)
    args=ap.parse_args()
    if args.run:
        result=report(args.run)
        print(json.dumps(result,indent=2))
        sys.exit(int(any(row['failed'] for row in result['cases'])))
    data=bundle()
    for name,run in data['runs'].items():
        print(name,[(x['case'],x['failed']) for x in run['cases'] if x['failed']])
    html=(ROOT/'evaluation/lease-template.html').read_text().replace('__REPORT__',json.dumps(data,separators=(',',':')).replace('<','\\u003c'))
    out=ROOT/'docs/lease-lab.html'
    if args.verify:
        supplied=json.loads(args.verify.read_text())
        require(not supplied.get('imported'),'Use --run on the original guest directory to check a local import')
        require(supplied['evidence']==data,'Evidence differs from independently reconstructed records')
        print('Evidence matches. Participant notes and classifications are self-reported.')
    elif args.check:
        require(out.read_text()==html,'Regenerate lease lab')
        require(all(not r['failed'] for name in ('release','repeat') for r in data['runs'][name]['cases']),'release checks failed')
    else:out.write_text(html)
