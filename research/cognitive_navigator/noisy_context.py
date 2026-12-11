"""Synthetic uncertainty-aware Boolean context navigation, isolated from core."""
from itertools import combinations, product
from math import exp, log
from random import Random
import json
from hashlib import sha256

N=5
G=tuple((s,t) for n in (0,1,2) for s in combinations(range(N),n)
        for t in product((0,1),repeat=2**n)
        if all(any(t[i]!=t[i^b] for i in range(len(t))) for b in (1<<j for j in range(n))))

def probability(h,x,noise):
    ss,t=h
    p=0.
    for bits in product((0,1),repeat=len(ss)):
        w=1.
        for s,b in zip(ss,bits):
            w*=.5 if x[s] is None else (1-noise if x[s]==b else noise)
        idx=sum(b<<(len(ss)-j-1) for j,b in enumerate(bits))
        p+=w*t[idx]
    return p

def fit(rows,noise):
    scores=[-len(h[0])*log(2) for h in G]
    for x,y in rows:
        for i,h in enumerate(G):
            p=probability(h,x,noise)
            # Independent 2% label corruption assumed by learner.
            p=.02+.96*p
            scores[i]+=log(p if y else 1-p)
    m=max(scores); weights=[exp(s-m) for s in scores]; z=sum(weights)
    return tuple(w/z for w in weights)

def posterior(weights,x,noise):
    return sum(w*probability(h,x,noise) for h,w in zip(G,weights))

def observation(x,rng,noise,missing):
    return tuple(None if rng.random()<missing else b^int(rng.random()<noise) for b in x)

def run():
    totals={}; episodes=[]
    for noise in (0.,.1,.2):
        stats={k:dict(correct=0,wrong=0,abstain=0,brier=0.) for k in ('map','posterior','selective')}
        for seed in range(24):
            rng=Random(20261211+seed)
            h=G[12+rng.randrange(100)]
            universe=list(product((0,1),repeat=N)); rng.shuffle(universe)
            train,challenge,hold=universe[:16],universe[16:24],universe[24:]
            truth=lambda x:int(probability(h,x,0.))
            def make(xs,repeats):
                return [(observation(x,rng,noise,.1),truth(x)^int(rng.random()<.02)) for x in xs for _ in range(repeats)]
            tr=make(train,4); ch=make(challenge,2)
            w=fit(tr+ch,noise); best=G[max(range(len(G)),key=w.__getitem__)]
            assert not set(train)&set(hold) and not set(challenge)&set(hold)
            for x in hold:
                for _ in range(8):
                    y=truth(x); obs=observation(x,rng,noise,.1)
                    p=posterior(w,obs,noise); q=probability(best,obs,noise)
                    for k,v in [('map',q),('posterior',p),('selective',p)]:
                        pred=int(v>=.5) if k!='selective' or max(v,1-v)>=.9 else None
                        s=stats[k]; s['brier']+=(v-y)**2
                        s['abstain' if pred is None else 'correct' if pred==y else 'wrong']+=1
            episodes.append({'noise':noise,'seed':seed,'top_weight':round(max(w),8),'correct_model':best==h})
        for s in stats.values():
            n=s['correct']+s['wrong']+s['abstain']; s['brier']=round(s['brier']/n,6)
        totals[str(noise)]=stats
    # No observations -> symmetric prior, no confident answer.
    assert abs(posterior(fit([],0.1),(None,)*N,.1)-.5)<1e-9
    assert all(sum(s[k] for k in ('correct','wrong','abstain'))==1536 for a in totals.values() for s in a.values())
    return {'grammar':len(G),'episodes':episodes,'totals':totals,'provider_calls':0}

if __name__=='__main__':
    r=run(); raw=json.dumps(r,sort_keys=True,separators=(',',':')).encode()
    print(json.dumps({k:v for k,v in r.items() if k!='episodes'},indent=2))
    print('sha256',sha256(raw).hexdigest())
