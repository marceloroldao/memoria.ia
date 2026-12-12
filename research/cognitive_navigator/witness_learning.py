"""M5.7: learn joint witness error distribution from verified history."""
from itertools import combinations, product
from math import exp, log
from random import Random
import json

X=tuple(product((0,1),repeat=6))
PROJ={k:tuple(tuple(sum(x[s]<<(k-1-j) for j,s in enumerate(ss)) for x in X)
              for ss in combinations(range(6),k)) for k in (3,4)}
ARMS=('fixed_independent','learned_independent','learned_joint','joint_unknown')

def likelihood(counts,kind):
    n=sum(counts)
    if kind=='joint': return [(c+1)/(n+8) for c in counts]
    rates=[.1]*3 if kind=='fixed' else [(1+sum(c for p,c in enumerate(counts) if p&(1<<j)))/(n+2) for j in range(3)]
    return [product_prob(p,rates) for p in range(8)]

def product_prob(p,rates):
    q=1.
    for j,r in enumerate(rates): q*=r if p&(1<<j) else 1-r
    return q

def logadd(a,b):
    m=max(a,b); return m+log(exp(a-m)+exp(b-m))

def posterior(rows,probs,unknown):
    lp=list(map(log,probs)); models=[]
    # Uniform prior over truth tables within each projection; duplicate functions
    # across projections intentionally receive multiplicity weight.
    for k in (3,4):
        prior=(.425 if unknown else .5)/len(PROJ[k])
        for p in PROJ[k]:
            a=[0.]*(1<<k); b=a.copy()
            for i,v in rows:
                a[p[i]]+=lp[v]; b[p[i]]+=lp[v^7]
            z=[logadd(u,v) for u,v in zip(a,b)]
            evidence=log(prior)+sum(q-log(2) for q in z)
            models.append((evidence,p,[exp(v-q) for v,q in zip(b,z)]))
    if unknown:
        # Independent fair label per distinct input, no generalization to holdout.
        evidence=log(.15)+sum(logadd(lp[v],lp[v^7])-log(2) for i,v in rows)
        models.append((evidence,None,None))
    mx=max(m[0] for m in models); weights=[exp(m[0]-mx) for m in models]; total=sum(weights)
    return [(w/total,p,v) for w,(_,p,v) in zip(weights,models)]

def run():
    stats={f'{mode}_{regime}':{a:dict(correct=0,wrong=0,abstain=0,unknown_alarm=0) for a in ARMS}
           for mode in ('known','novel','outside') for regime in ('independent','correlated')}
    for mode in ('known','novel','outside'):
        for regime in ('independent','correlated'):
            for seed in range(100):
                rng=Random(770031+seed); k={'known':3,'novel':4,'outside':5}[mode]
                ss=rng.sample(range(6),k)
                def truth(x):
                    v=[x[s] for s in ss]
                    return sum(v)%2 if seed%2==0 else (sum(v[:-2])%2)^(v[-2]&v[-1])
                def error():
                    if regime=='independent': bits=[rng.random()<r for r in (.05,.15,.25)]
                    else:
                        shock=rng.random()<.22
                        bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.14]
                    return sum(int(v)<<j for j,v in enumerate(bits))
                counts=[0]*8
                for _ in range(128): counts[error()]+=1
                order=list(range(64)); rng.shuffle(order)
                rows=[(i,7*truth(X[i])^error()) for i in order[:36]]
                for arm in ARMS:
                    kind='fixed' if arm=='fixed_independent' else 'independent' if arm=='learned_independent' else 'joint'
                    models=posterior(rows,likelihood(counts,kind),arm=='joint_unknown')
                    t=stats[f'{mode}_{regime}'][arm]
                    u=sum(w for w,p,v in models if p is None); t['unknown_alarm']+=u>=.5
                    for i in order[36:]:
                        q=sum(w*(.5 if p is None else v[p[i]]) for w,p,v in models)
                        pred=1 if q>=.95 else 0 if q<=.05 else None
                        t['abstain' if pred is None else 'correct' if pred==truth(X[i]) else 'wrong']+=1
    for g in stats.values():
        for t in g.values(): assert sum(t[k] for k in ('correct','wrong','abstain'))==2800
    return dict(episodes=600,verified_history=128,observed=36,holdout=28,witnesses=3,stats=stats,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
