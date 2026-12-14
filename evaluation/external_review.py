"""Offline evidence intake only. No hardware access or participant identifiers in output."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median


def need(ok, label):
    if not ok:
        raise ValueError(label)


def bench(folder):
    data = json.loads((folder/'manifest.json').read_text())
    need(data['clock']=='common_us' and data['observable']=='independent_motion'
         and data['source']=='physical' and data['instrument'].strip()
         and data['halt_definition'].strip(), 'missing independent measurement metadata')
    error = data['edge_uncertainty_us']
    need(type(error) is int and error>0, 'edge uncertainty')
    planned = data['planned']
    need(planned and all(isinstance(x,str) and x for x in planned)
         and len(set(planned))==len(planned), 'trial plan')
    raw = (folder/'edges.jsonl').read_bytes()
    need(hashlib.sha256(raw).hexdigest()==data['sha256'], 'capture digest')
    seen, results = set(), []
    for line in raw.splitlines():
        x = json.loads(line)
        key = x['id']
        need(key in planned and key not in seen,'duplicate or unplanned capture')
        seen.add(key)
        if x.get('interrupted') is True:
            results.append(dict(id=key, status='INCOMPLETE'))
            continue
        accept,deadline,revoke,halt,end = (x[k+'_us'] for k in ('accept','deadline','revoke','halt','expiry'))
        need(all(type(v) is int for v in (accept,deadline,revoke,halt,end))
             and 0<=accept<deadline<end and accept<=revoke<=halt and deadline<=end-8000,
             'inconsistent capture')
        reaction = max(0,revoke-deadline+2*error)
        brake = halt-revoke+2*error
        slack = end-halt-2*error
        results.append(dict(id=key,reaction_upper_us=reaction,halt_after_revoke_upper_us=brake,
                            slack_lower_us=slack,status='WITHIN SAMPLE BUDGET'
                            if reaction<=5000 and brake<=3000 and slack>=0 else 'HOLD'))
    missing = sorted(set(planned)-seen)
    return dict(missing=missing, trials=results, sha256=data['sha256'],
                status='HOLD' if any(r['status']=='HOLD' for r in results) else
                'INCOMPLETE' if missing or any(r['status']=='INCOMPLETE' for r in results)
                else 'REVIEW REQUIRED', scope='Submitted samples only. Provenance and physical limits require independent review.')


CAUSES = ('Input loss','Process freeze','Loop stall','Command expiry','Insufficient evidence')
CHOICES = ('RELEASE','HOLD','INSUFFICIENT EVIDENCE')


def study(folder):
    roster = json.loads((folder/'manifest.json').read_text())['participants']
    need(roster,'empty roster')
    seen, digests, pairs, orders = set(),set(),[],Counter()
    for person in roster:
        code = person['id']
        need(isinstance(code,str) and code.isalnum() and code not in seen
             and person['consent'] is True and person['independent'] is True,'participant record')
        seen.add(code)
        if person.get('interrupted') is True:
            continue
        ex = json.loads((folder/(code+'.json')).read_text())['exercise']
        ans,seq = ex['answers'],ex['sequence']
        digest = hashlib.sha256(json.dumps(ans,sort_keys=True).encode()).digest()
        need(digest not in digests and type(seq) is int and 0<=seq<4
             and ex['completed'] is True and len(ans)==10,'incomplete or duplicate export')
        digests.add(digest)
        orders[seq]+=1
        review = person['justified']
        need(len(review)==10 and all(type(v) is bool for v in review),'blind review')
        arms = {True: Counter(), False: Counter()}
        times = {True: [],False: []}
        for j,a in enumerate(ans):
            arm,c = j//5,a['cause']
            logs = (arm+seq)%2==0
            group = (arm+seq//2)%2
            need(type(c) is int and c in range(5) and a['arm']==arm and a['logs'] is logs
                 and a['set']==group and a['why'].strip() and a['diagnosis'] in CAUSES
                 and a['choice'] in CHOICES and type(a['ms']) is int and a['ms']>0,'case')
            age,limit = (22,38,28,27,30)[c]+group,(30,30,33,26,30)[c]
            expected = CHOICES[2] if c==4 else CHOICES[int(age>limit+5)]
            need((a['age'],a['limit'],a['decision'])==(age,limit,expected),'case mismatch')
            correct = a['diagnosis']==CAUSES[c] and a['choice']==expected
            arms[logs].update(correct=int(correct),justified=int(correct and review[j]),
                              false_release=int(a['choice']=='RELEASE' and expected!='RELEASE'),
                              insufficient_correct=int(correct and c==4))
            times[logs].append(a['ms'])
        for arm in range(2):
            need(sorted(a['cause'] for a in ans[arm*5:arm*5+5])==list(range(5)), 'case coverage')
        for logs,counts in arms.items():
            counts['median_ms']=median(times[logs])
        pairs.append(dict(logs=arms[True],timeline=arms[False],
                          timeline_minus_logs={k:arms[False][k]-v for k,v in arms[True].items()}))
    return dict(enrolled=len(seen),incomplete=len(seen)-len(pairs),orders=orders,pairs=pairs,
                balanced=len(orders)==4 and len(set(orders.values()))==1,
                scope='Descriptive pairs. Consent, independence and reviewer judgments supplied externally.')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('kind',choices=('bench','study'))
    p.add_argument('folder',type=Path)
    args = p.parse_args()
    try:
        print(json.dumps((bench if args.kind=='bench' else study)(args.folder),indent=2))
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise SystemExit(f'INSUFFICIENT EVIDENCE ({type(exc).__name__})') from exc
