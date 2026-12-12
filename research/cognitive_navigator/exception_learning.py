"""M6.4: learn localized residual structure from exact verified probes."""
from itertools import combinations, product
from math import comb
from random import Random
import json

X=tuple(product((0,1),repeat=6))
REGIONS=tuple(sum(1<<i for i,x in enumerate(X) if tuple(x[s] for s in ss)==v)
              for ss in combinations(range(6),3) for v in product((0,1),repeat=3))
FULL=(1<<64)-1
MODES=('stable','structured','random8','global','outside')
ARMS=('reject','patch','mixture','mixture_active')

def posterior(seen,flips):
    n=seen.bit_count(); d=flips.bit_count()
    candidates=[r for r in REGIONS if r&seen==flips]
    # Prior masses: stable .2, region .4, arbitrary eight .2, global .1, iid .1.
    weights=[.2*int(not flips),.4/len(REGIONS)*len(candidates),
             .2*comb(64-n,8-d)/comb(64,8) if 0<=8-d<=64-n else 0.,
             .1*int(flips==seen),.1*2**(-n)]
    z=sum(weights)
    return candidates,[w/z for w in weights],(8-d)/(64-n) if 0<=8-d<=64-n and n<64 else 0.

def probability(post,i):
    rs,w,p=post
    return w[1]*sum((r>>i)&1 for r in rs)/len(rs) + w[2]*p+w[3]+w[4]*.5 if rs else w[2]*p+w[3]+w[4]*.5

def run(seeds=100):
    stats={str(b):{m:{a:dict(correct=0,wrong=0,abstain=0,forced_correct=0,region_exact=0) for a in ARMS} for m in MODES} for b in (8,16,24)}
    for mi,mode in enumerate(MODES):
        for seed in range(seeds):
            rng=Random(640019+10000*mi+seed)
            ss=rng.sample(range(6),3)
            historical=[sum(x[s] for s in ss)%2 for x in X]
            # The historical competence is learned from all 64 verified input/output pairs.
            base=tuple(historical)
            delta={'stable':0,'structured':rng.choice(REGIONS),'random8':sum(1<<i for i in rng.sample(range(64),8)), 'global':FULL,'outside':sum(1<<i for i in rng.sample(range(64),24))}[mode]
            truth=tuple(y^((delta>>i)&1) for i,y in enumerate(base))
            order=list(range(64)); rng.shuffle(order); pool0=order[:40]; hold=order[40:]
            for budget in (8,16,24):
                for arm in ARMS:
                    seen=flips=0; pool=pool0.copy()
                    for _ in range(budget):
                        if arm=='mixture_active':
                            post=posterior(seen,flips)
                            i=max(pool,key=lambda i:(probability(post,i)*(1-probability(post,i)),-i))
                        else: i=pool[0]
                        pool.remove(i); seen|=1<<i; flips|=(truth[i]^base[i])<<i
                    rs,w,p=posterior(seen,flips); s=stats[str(budget)][mode][arm]
                    # Patch-only consensus over stable, region and global residuals; no random/unknown alternatives.
                    possible=([0] if not flips else [])+rs+([FULL] if flips==seen else [])
                    s['region_exact']+=int(len(possible)==1 and possible[0]==delta)
                    for i in hold:
                        q=probability((rs,w,p),i)
                        s['forced_correct']+=int((base[i]^int(q>=.5))==truth[i])
                        if arm=='reject': pred=base[i] if not flips else None
                        elif arm=='patch':
                            ys={base[i]^((r>>i)&1) for r in possible}; pred=next(iter(ys)) if len(ys)==1 else None
                        else: pred=base[i]^int(q>=.95) if q>=.95 or q<=.05 else None
                        s['abstain' if pred is None else 'correct' if pred==truth[i] else 'wrong']+=1
    for modes in stats.values():
        for group in modes.values():
            for s in group.values(): assert s['correct']+s['wrong']+s['abstain']==seeds*24
    assert len(set(REGIONS))==160
    return dict(episodes=seeds*len(MODES),holdout=24,verified_budgets=[8,16,24],regions=len(REGIONS),stats=stats,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
