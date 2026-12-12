"""M6.0: temporal witness reliability and structural unknown model."""
from itertools import combinations, product
from math import exp, log
from random import Random
import json

X=tuple(product((0,1),repeat=6))
PROJ={k:tuple(tuple(sum(x[s]<<(k-1-j) for j,s in enumerate(ss)) for x in X)
              for ss in combinations(range(6),k)) for k in (3,4)}
ARMS=('frozen','recent16','fixed_share','archive')
MODES={'stable':('AAA','333'),'source':('ABA','333'),
       'structure':('AAA','353'),'both':('ABA','353'),
       'novel':('ABA','343')}

def dist(rows):
    counts=[1]*8
    for e in rows: counts[e]+=1
    return tuple(v/(len(rows)+8) for v in counts)

def pattern(rng,r):
    if r=='A': bits=[rng.random()<p for p in (.04,.12,.30)]
    else:
        shock=rng.random()<.75
        bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.08]
    return sum(int(b)<<j for j,b in enumerate(bits))

def mix(ex,w): return tuple(sum(a*p[i] for a,p in zip(w,ex)) for i in range(8))
def update(ex,w,e):
    u=[a*p[e] for a,p in zip(w,ex)]; z=sum(u)
    return [.96*v/z+.04/len(u) for v in u]

class Memory:
    def __init__(self,h):
        self.h=list(h); self.frozen=dist(h); self.fw=[.25]*4
        self.archive=[self.frozen]; self.aw=[.5,.5]; self.n=0; self.last=-40
    def experts(self):
        r=dist(self.h[-16:]); return [self.frozen,dist(self.h),r,dist(self.h[-48:])],[*self.archive,r]
    def predict(self):
        f,a=self.experts(); return self.frozen,f[2],mix(f,self.fw),mix(a,self.aw)
    def observe(self,e):
        f,a=self.experts(); self.fw=update(f,self.fw,e); self.aw=update(a,self.aw,e)
        self.h.append(e); self.n+=1
        if self.n<40 or self.n%8 or self.n-self.last<40 or len(self.archive)>=5: return
        c=dist(self.h[-40:-16]); v=self.h[-16:]
        def loss(p): return -sum(log(p[e]) for e in v)/len(v)
        if min(map(loss,self.archive))-loss(c)>=.20 and min(sum(abs(x-y) for x,y in zip(p,c))/2 for p in self.archive)>=.25:
            self.archive.append(c); self.last=self.n
            self.aw=[.75*w for w in self.aw[:-1]]+[.25,.75*self.aw[-1]]

def logadd(a,b):
    m=max(a,b)
    if m==float('-inf'): return m
    return m+log(exp(a-m)+exp(b-m))

def infer(rows):
    models=[]
    for k in (3,4):
        for proj in PROJ[k]:
            a=[0.]*(1<<k); b=a.copy()
            for i,l0,l1 in rows: a[proj[i]]+=l0; b[proj[i]]+=l1
            z=[logadd(u,v) for u,v in zip(a,b)]
            if any(q==float('-inf') for q in z): continue
            models.append((log(.425/len(PROJ[k]))+sum(q-log(2) for q in z),proj,[exp(v-q) for v,q in zip(b,z)]))
    models.append((log(.15)+sum(logadd(a,b)-log(2) for _,a,b in rows),None,None))
    m=max(e for e,_,_ in models); w=[exp(e-m) for e,_,_ in models]; z=sum(w)
    return [(v/z,p,q) for v,(_,p,q) in zip(w,models)]

def blank(): return dict(correct=0,wrong=0,abstain=0,forced_correct=0,unknown_alarm=0,blocks=0,logloss=0.)

def run(seeds=40):
    stats={m:{str(p):{a:blank() for a in ARMS} for p in range(3)} for m in MODES}
    for mi,(mode,(rs,ks)) in enumerate(MODES.items()):
        for seed in range(seeds):
            rng=Random(601003+mi*10000+seed); mem=Memory([pattern(rng,'A') for _ in range(96)])
            rules={k:rng.sample(range(6),k) for k in (3,4,5)}
            for block in range(15):
                phase=block//5; r=rs[phase]; k=int(ks[phase]); ss=rules[k]
                truth=[sum(x[s] for s in ss)%2 for x in X]
                order=list(range(64)); rng.shuffle(order); rows=[[] for _ in ARMS]
                for j,i in enumerate(order[:36]):
                    e=pattern(rng,r); v=7*truth[i]^e; ps=mem.predict()
                    verified=j%4==3
                    for rr,p in zip(rows,ps):
                        l0,l1=log(p[v]),log(p[v^7])
                        if verified:
                            if truth[i]: l0=float('-inf')
                            else: l1=float('-inf')
                        rr.append((i,l0,l1))
                    if verified: mem.observe(e)
                for arm,rr in zip(ARMS,rows):
                    models=infer(rr); s=stats[mode][str(phase)][arm]; s['blocks']+=1
                    u=sum(w for w,p,q in models if p is None); s['unknown_alarm']+=u>=.5
                    for i in order[36:]:
                        q=sum(w*(.5 if p is None else v[p[i]]) for w,p,v in models)
                        q=max(1e-15,min(1-1e-15,q)); y=truth[i]
                        s['forced_correct']+=int(q>=.5)==y
                        pred=1 if q>=.95 else 0 if q<=.05 else None
                        s['abstain' if pred is None else 'correct' if pred==y else 'wrong']+=1
                        s['logloss']-=log(q if y else 1-q)
    for phases in stats.values():
        for group in phases.values():
            for s in group.values():
                assert s['blocks']==seeds*5 and sum(s[k] for k in ('correct','wrong','abstain'))==seeds*5*28
                s['logloss']=round(s['logloss']/(seeds*5*28),6)
    return dict(episodes=seeds*len(MODES),blocks_per_episode=15,history=96,observed_per_block=36,verified_per_block=9,holdout_per_block=28,stats=stats,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
