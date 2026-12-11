"""Synthetic recurring regimes with sparse trusted feedback; no core writes."""
from collections import deque
from itertools import permutations
from math import log, exp
from random import Random
import json
from hashlib import sha256

N=5
WINDOW=16
EVIDENCE=8

def rates(rows):
    return tuple((1+sum(b[i]!=y for y,b in rows if b[i] is not None))/(2+sum(b[i] is not None for y,b in rows)) for i in range(N))

def likelihood(rows,r):
    return sum(log(p if v!=y else 1-p) for y,b in rows for v,p in zip(b,r) if v is not None)

def predict(b,r):
    s=sum((2*v-1)*log((1-p)/p) for v,p in zip(b,r) if v is not None)
    return int(s>0) if s else None

def recall(archive,recent):
    local=rates(recent)
    candidates=[*archive,local]
    evidence=list(recent)[-EVIDENCE:]
    scores=[likelihood(evidence,r) for r in candidates]
    # Conservative: select archived regime only with a 4:1 likelihood advantage
    # over every alternative, including recent estimates (fitted on same evidence).
    best=max(range(len(scores)),key=scores.__getitem__)
    gap=scores[best]-max(s for i,s in enumerate(scores) if i!=best)
    return (candidates[best],best) if best<len(archive) and gap>=log(4) else (local,None)

def run():
    arms=('frozen','cumulative','window','recall','oracle')
    metrics={phase:{k:dict(correct=0,wrong=0,abstain=0) for k in arms} for phase in ('return32','return128','novel128','stable128','gradual128')}
    picks={p:dict(a=0,b=0,local=0) for p in metrics}; feedback=0
    for seed in range(120):
        rng=Random(92317+seed)
        a=[.05,.15,.35,.65,.8]; rng.shuffle(a); b=a[::-1]; c=a[2:]+a[:2]
        def sample(r):
            y=rng.randrange(2)
            return y,tuple(None if rng.random()<.1 else y^int(rng.random()<p) for p in r)
        # Historical episodes supplied as separate batches, without true rates.
        historical=[[sample(r) for _ in range(96)] for r in (a,b)]
        archive=tuple(rates(h) for h in historical)
        all_rows=sum(historical,[]); recent=deque(historical[1],maxlen=WINDOW)
        mode=('return','novel','stable','gradual')[seed%4]
        change=rng.randrange(96,129)
        for t in range(change+128):
            if t<change or mode=='stable': r=b
            elif mode=='return': r=a
            elif mode=='novel': r=c
            else:
                alpha=min(1,(t-change+1)/64); r=[(1-alpha)*x+alpha*z for x,z in zip(b,a)]
            y,bits=sample(r)
            selected,idx=recall(archive,recent)
            policies=dict(frozen=archive[1],cumulative=rates(all_rows),window=rates(recent),recall=selected,oracle=r)
            if t>=change:
                phases=[mode+'128']+(['return32'] if mode=='return' and t-change<32 else [])
                for phase in phases:
                    picks[phase]['local' if idx is None else 'a' if idx==0 else 'b']+=1
                    for k,rr in policies.items():
                        p=predict(bits,rr); metrics[phase][k]['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
            # All arms receive the same label only every fourth step, after prediction.
            if t%4==0:
                all_rows.append((y,bits)); recent.append((y,bits)); feedback+=1
    for phase,m in metrics.items():
        n=30*(32 if phase=='return32' else 128)
        assert all(sum(t.values())==n for t in m.values())
        assert sum(picks[phase].values())==n
    assert predict((None,)*N,(.1,)*N) is None
    return dict(episodes=120,metrics=metrics,archive_selections=picks,online_feedback=feedback,provider_calls=0)

if __name__=='__main__':
    r=run(); print(json.dumps(r,sort_keys=True,indent=2)); print('sha256',sha256(json.dumps(r,sort_keys=True,separators=(',',':')).encode()).hexdigest())
