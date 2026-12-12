"""M6.1: validated structural snapshots as a prior, with fresh inference retained."""
from itertools import combinations, product
from math import exp, log
from random import Random
import json

X=tuple(product((0,1),repeat=6))
PROJ={k:tuple(tuple(sum(x[s]<<(k-1-j) for j,s in enumerate(ss)) for x in X)
              for ss in combinations(range(6),k)) for k in (3,4)}
MODES={'stable':('AAA','333'),'source':('ABA','333'),'return':('AAA','343'),
       'outside':('AAA','353'),'both':('ABA','353')}
ARMS=('scratch','recall')
NEG=float('-inf')

def pattern(rng,r):
    if r=='A': bits=[rng.random()<p for p in (.04,.12,.30)]
    else:
        shock=rng.random()<.75
        bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.08]
    return sum(int(b)<<j for j,b in enumerate(bits))

def distribution(h):
    c=[1]*8
    for e in h[-16:]: c[e]+=1
    return [v/sum(c) for v in c]

def logadd(a,b):
    m=max(a,b)
    return m if m==NEG else m+log(exp(a-m)+exp(b-m))

def fresh(rows):
    models=[]
    for k in (3,4):
        for p in PROJ[k]:
            a=[0.]*(1<<k); b=a.copy()
            for i,l0,l1 in rows: a[p[i]]+=l0; b[p[i]]+=l1
            z=[logadd(u,v) for u,v in zip(a,b)]
            if NEG in z: continue
            models.append((log(.425/len(PROJ[k]))+sum(q-log(2) for q in z),p,tuple(exp(v-q) for v,q in zip(b,z))))
    models.append((log(.15)+sum(logadd(a,b)-log(2) for _,a,b in rows),None,None))
    return models

def predict(models,rows,archive=()):
    if archive:
        models=[(e+log(.65),p,v) for e,p,v in models]
        identity=tuple(range(64))
        for rule in archive:
            e=log(.35/len(archive))+sum((a,b)[rule[i]] for i,a,b in rows)
            models.append((e,identity,rule))
    m=max(e for e,_,_ in models); weights=[exp(e-m) for e,_,_ in models]; z=sum(weights)
    return [(w/z,p,v) for w,(_,p,v) in zip(weights,models)]

def candidate(rows):
    models=predict(fresh(rows),rows)
    w,p,v=max(models,key=lambda m:m[0])
    if p is None or w<.5 or min(max(q,1-q) for q in v)<.8: return None
    return tuple(int(v[p[i]]>=.5) for i in range(64))

def blank(): return dict(correct=0,wrong=0,abstain=0,unknown=0,forced_correct=0)

def score(s,models,hold,truth):
    s['unknown']+=sum(w for w,p,v in models if p is None)>=.5
    for i in hold:
        q=sum(w*(.5 if p is None else v[p[i]]) for w,p,v in models)
        s['forced_correct']+=int(q>=.5)==truth[i]
        pred=1 if q>=.95 else 0 if q<=.05 else None
        s['abstain' if pred is None else 'correct' if pred==truth[i] else 'wrong']+=1

def run(seeds=40):
    stats={m:{str(b):{stage:{a:blank() for a in ARMS} for stage in ('early','late')} for b in range(12)} for m in MODES}
    admissions={m:dict(accepted=0,incorrect=0,rejected=0,duplicate=0,candidates=0) for m in MODES}
    for mi,(mode,(rs,ks)) in enumerate(MODES.items()):
        for seed in range(seeds):
            rng=Random(610019+mi*10000+seed); h=[pattern(rng,'A') for _ in range(96)]; archive=[]
            rules={k:rng.sample(range(6),k) for k in (3,4,5)}
            for block in range(12):
                phase=block//4; r=rs[phase]; k=int(ks[phase]); ss=rules[k]
                truth=tuple(sum(x[s] for s in ss)%2 if seed%2==0 else (sum(x[s] for s in ss[:-2])%2)^(x[ss[-2]]&x[ss[-1]]) for x in X)
                order=list(range(64)); rng.shuffle(order); rows=[]
                for j,i in enumerate(order[:36]):
                    e=pattern(rng,r); v=7*truth[i]^e; p=distribution(h)
                    a,b=log(p[v]),log(p[v^7]); verified=j%4==3 or j>=24
                    if verified:
                        if truth[i]: a=NEG
                        else: b=NEG
                        h.append(e)
                    rows.append((i,a,b))
                for stage,n in [('early',8),('late',36)]:
                    evidence=rows[:n]; models=fresh(evidence)
                    for arm in ARMS:
                        score(stats[mode][str(block)][stage][arm],predict(models,evidence,archive if arm=='recall' else ()),order[36:],truth)
                # Admission AFTER all evaluation forecasts, using separate verified challenge only.
                rule=candidate(rows[:24]); d=admissions[mode]
                if rule is not None:
                    d['candidates']+=1
                    if any((a,b)[rule[i]]==NEG for i,a,b in rows[24:]): d['rejected']+=1
                    elif rule in archive: d['duplicate']+=1
                    elif len(archive)<8:
                        archive.append(rule); d['accepted']+=1; d['incorrect']+=rule!=truth
    for blocks in stats.values():
        for stages in blocks.values():
            for group in stages.values():
                for s in group.values(): assert sum(s[k] for k in ('correct','wrong','abstain'))==seeds*28
    return dict(episodes=seeds*len(MODES),blocks_per_episode=12,observed=36,verified=18,early_observed=8,early_verified=2,holdout=28,stats=stats,admissions=admissions,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
