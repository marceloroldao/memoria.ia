"""Synthetic autonomous admission of reusable sensor-fusion strategies."""
from collections import deque
from math import exp, log
from random import Random
import json
from hashlib import sha256

N=5
TRAIN=24
VALID=16
MAX_NEW=4
MARGIN=.04


def estimate(rows):
    return tuple((1+sum(b[i]!=y for y,b in rows if b[i] is not None))/(2+sum(b[i] is not None for y,b in rows)) for i in range(N))


def prob(bits,rates):
    s=sum((2*v-1)*log((1-r)/r) for v,r in zip(bits,rates) if v is not None)
    return 1/(1+exp(-s))


def loss(p,y):
    return -log(max(1e-12,p if y else 1-p))


class Navigator:
    def __init__(self,archive,initial,allow_new):
        self.archive=list(archive)
        self.recent=deque(initial,maxlen=16)
        self.weights=[1/3]*3
        self.allow_new=allow_new
        self.block=[]
        self.candidate=None
        self.scores=[]
        self.admissions=[]
        self.rejected=0
        self.proposed=0

    def forecast(self,bits):
        ps=[prob(bits,r) for r in self.archive+[estimate(self.recent)]]
        return sum(w*p for w,p in zip(self.weights,ps)),ps

    def observe(self,t,y,bits,p,ps):
        # All scores use forecasts computed before the current label.
        q=[w*(v if y else 1-v) for w,v in zip(self.weights,ps)]
        z=sum(q)
        self.weights=[.92*v/z+.08/len(q) for v in q]
        self.recent.append((y,bits))
        if not self.allow_new or len(self.admissions)>=MAX_NEW:
            return
        if self.candidate is None:
            self.block.append((y,bits))
            if len(self.block)==TRAIN:
                self.candidate=estimate(self.block)
                self.block=[]
                self.scores=[]
                self.proposed+=1
        else:
            self.scores.append(loss(p,y)-loss(prob(bits,self.candidate),y))
            if len(self.scores)==VALID:
                distinct=min(sum(abs(a-b) for a,b in zip(r,self.candidate))/N for r in self.archive)>=.12
                gain=sum(self.scores)/VALID
                if distinct and gain>=MARGIN:
                    self.archive.append(self.candidate)
                    self.weights=[.8*w for w in self.weights[:-1]]+[.2,.8*self.weights[-1]]
                    self.admissions.append(t)
                else:
                    self.rejected+=1
                self.candidate=None
                self.scores=[]
        assert abs(sum(self.weights)-1)<1e-9


def run():
    phases=('stable','return','novel','novel_return')
    stats={m:{k:[0,0,0.] for k in ('fixed','growing','recent','oracle')} for m in phases}
    early={k:[0,0,0.] for k in ('fixed','growing','recent','oracle')}
    counts={m:dict(proposed=0,admitted=0,rejected=0,episodes_admitted=0,feedback=0) for m in phases}
    for seed in range(160):
        rng=Random(903711+seed)
        a=[.05,.15,.35,.65,.8]; rng.shuffle(a); b=a[::-1]; c=a[2:]+a[:2]
        def sample(r):
            y=rng.randrange(2)
            return y,tuple(None if rng.random()<.1 else y^int(rng.random()<p) for p in r)
        h1=[sample(a) for _ in range(96)]; h2=[sample(b) for _ in range(96)]
        archive=[estimate(h1),estimate(h2)]
        fixed=Navigator(archive,h2,False); growing=Navigator(archive,h2,True)
        mode=phases[seed%4]
        for t in range(960):
            if t<160 or mode=='stable': r=b
            elif mode=='return': r=a
            elif mode=='novel': r=c
            else: r=c if t<480 or t>=640 else b
            y,bits=sample(r)
            p0,ps0=fixed.forecast(bits); p1,ps1=growing.forecast(bits)
            ps=(p0,p1,prob(bits,estimate(fixed.recent)),prob(bits,r))
            if t>=160:
                for k,p in zip(stats[mode],ps):
                    for group in [stats[mode]]+([early] if mode=='novel_return' and 640<=t<704 else []):
                        s=group[k]; s[int(int(p>=.5)!=y)]+=1; s[2]+=(p-y)**2
            if t%4==0:
                fixed.observe(t,y,bits,p0,ps0); growing.observe(t,y,bits,p1,ps1)
                counts[mode]['feedback']+=1
        counts[mode]['proposed']+=growing.proposed
        counts[mode]['admitted']+=len(growing.admissions)
        counts[mode]['rejected']+=growing.rejected
        counts[mode]['episodes_admitted']+=bool(growing.admissions)
    for group in [*stats.values(),early]:
        for s in group.values():
            n=s[0]+s[1]; s[2]=round(s[2]/n,8)
    assert all(s[0]+s[1]==32000 for group in stats.values() for s in group.values())
    assert all(s[0]+s[1]==2560 for s in early.values())
    assert all(c['admitted']+c['rejected']<=c['proposed'] for c in counts.values())
    return dict(episodes=160,stats=stats,early_novel_return=early,admission=counts,provider_calls=0)

if __name__=='__main__':
    r=run(); print(json.dumps(r,sort_keys=True,indent=2)); print('sha256',sha256(json.dumps(r,sort_keys=True,separators=(',',':')).encode()).hexdigest())
