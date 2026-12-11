"""Synthetic prequential strategy weighting, with equal sparse feedback."""
from collections import deque
from random import Random
from math import log, exp
import json
from hashlib import sha256

N=5
NAMES=('archive_a','archive_b','cumulative','recent')
ARMS=NAMES+('uniform','adaptive','oracle')

def estimate(rows):
    return tuple((1+sum(v[i]!=y for y,v in rows if v[i] is not None))/(2+sum(v[i] is not None for y,v in rows)) for i in range(N))

def prob(bits,rates):
    s=sum((2*v-1)*log((1-r)/r) for v,r in zip(bits,rates) if v is not None)
    return 1/(1+exp(-s))

def update(weights,probs,y,share=.08):
    q=[w*(p if y else 1-p) for w,p in zip(weights,probs)]
    z=sum(q)
    return [(1-share)*v/z+share/len(q) for v in q]

def run():
    phases=('return','novel','gradual','stable')
    stats={p:{a:[0,0,0.] for a in ARMS} for p in phases+('return32',)}
    weights_sum={p:[0.]*4 for p in phases}; feedback=0
    for seed in range(160):
        rng=Random(381203+seed)
        a=[.05,.15,.35,.65,.8]; rng.shuffle(a); b=a[::-1]; c=a[2:]+a[:2]
        def sample(r):
            y=rng.randrange(2); return y,tuple(None if rng.random()<.1 else y^int(rng.random()<p) for p in r)
        h1=[sample(a) for _ in range(96)]; h2=[sample(b) for _ in range(96)]
        ra,rb=estimate(h1),estimate(h2); history=h1+h2; recent=deque(h2,maxlen=16)
        cumulative=estimate(history); local=estimate(recent); weights=[.25]*4
        mode=phases[seed%4]; change=rng.randrange(96,129)
        for t in range(change+128):
            if t<change or mode=='stable': r=b
            elif mode=='return': r=a
            elif mode=='novel': r=c
            else:
                f=min(1,(t-change+1)/64); r=[(1-f)*x+f*z for x,z in zip(b,a)]
            y,bits=sample(r)
            ps=[prob(bits,rr) for rr in (ra,rb,cumulative,local)]
            predictions=ps+[sum(ps)/4,sum(w*p for w,p in zip(weights,ps)),prob(bits,r)]
            if t>=change:
                for j,w in enumerate(weights): weights_sum[mode][j]+=w
                for phase in [mode]+(['return32'] if mode=='return' and t-change<32 else []):
                    for k,p in zip(ARMS,predictions):
                        s=stats[phase][k]; s[int(int(p>=.5)!=y)]+=1; s[2]+=(p-y)**2
            # Identical reference availability; never use current y before prediction.
            if t%4==0:
                weights=update(weights,ps,y); history.append((y,bits)); recent.append((y,bits))
                cumulative=estimate(history); local=estimate(recent); feedback+=1
    for phase,m in stats.items():
        n=40*(32 if phase=='return32' else 128)
        for s in m.values():
            assert s[0]+s[1]==n; s[2]=round(s[2]/n,8)
    assert abs(sum(update([.25]*4,[.5]*4,1))-1)<1e-12
    assert update([.25]*4,[.9,.1,.1,.1],1)[0]>.25
    return dict(episodes=160,stats=stats,mean_weights={p:[round(w/5120,8) for w in ws] for p,ws in weights_sum.items()},feedback=feedback,provider_calls=0)

if __name__=='__main__':
    r=run(); print(json.dumps(r,sort_keys=True,indent=2)); print('sha256',sha256(json.dumps(r,sort_keys=True,separators=(',',':')).encode()).hexdigest())
