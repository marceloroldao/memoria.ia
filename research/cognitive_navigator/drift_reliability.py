"""Unannounced source drift with equal trusted feedback budgets (synthetic)."""
from collections import deque
from math import log
from random import Random
import json
from hashlib import sha256

N=5
W=32
THRESHOLD=.35

def rates(rows):
    return [(1+sum(b[i]!=y for y,b in rows if b[i] is not None))/(2+sum(b[i] is not None for y,b in rows)) for i in range(N)]

def predict(bits,r):
    s=sum((2*b-1)*log((1-p)/p) for b,p in zip(bits,r) if b is not None)
    return int(s>0) if s else None

def run():
    totals={k:{'correct':0,'wrong':0,'abstain':0} for k in ('frozen','cumulative','window','detector','oracle')}
    alarms=[]; false_alarms=0; stationary_alarms=0; missed=0; feedback=0
    for seed in range(120):
        rng=Random(20261211+seed)
        base=[.05,.15,.35,.65,.8]; rng.shuffle(base)
        change=rng.randrange(140,221) if seed<80 else None
        shifted=base[::-1]
        def sample(r):
            y=rng.randrange(2); return y,tuple(None if rng.random()<.1 else y^int(rng.random()<p) for p in r)
        init=[sample(base) for _ in range(80)]
        frozen=rates(init); cumulative=list(init); window=deque(init,maxlen=W); history=list(init); recent=deque(maxlen=W)
        baseline=rates(history); detected=[]
        for t in range(360):
            r=shifted if change is not None and t>=change else base
            y,b=sample(r)
            # All policies predict before receiving the same reference label.
            policies={'frozen':frozen,'cumulative':rates(cumulative),'window':rates(window),'detector':rates(history),'oracle':r}
            if change is not None and t>=change:
                for k,p in policies.items():
                    pred=predict(b,p); totals[k]['abstain' if pred is None else 'correct' if pred==y else 'wrong']+=1
            cumulative.append((y,b)); window.append((y,b)); history.append((y,b)); recent.append((y,b)); feedback+=1
            if len(recent)==W and (t+1)%8==0:
                short=rates(recent)
                # Alarm requires disagreement in at least two sources.
                if sum(abs(a-b)>=THRESHOLD for a,b in zip(short,baseline))>=2:
                    detected.append(t); history=list(recent); baseline=rates(history); recent.clear()
        if change is None: stationary_alarms+=len(detected)
        else:
            false_alarms+=sum(t<change for t in detected)
            post=[t for t in detected if t>=change]
            if post: alarms.append(post[0]-change)
            else: missed+=1
    assert len(alarms)+missed==80
    assert totals['detector']['wrong']<totals['frozen']['wrong']
    assert len({sum(x.values()) for x in totals.values()})==1
    return {'episodes':120,'shift_episodes':80,'stationary_episodes':40,'totals_post_shift':totals,'detected':len(alarms),'missed':missed,'median_delay':sorted(alarms)[len(alarms)//2],'max_delay':max(alarms),'false_alarms_before_shift':false_alarms,'stationary_alarms':stationary_alarms,'online_feedback_per_arm':feedback,'provider_calls':0}
if __name__=='__main__':
    r=run(); print(json.dumps(r,sort_keys=True,indent=2)); print('sha256',sha256(json.dumps(r,sort_keys=True,separators=(',',':')).encode()).hexdigest())
