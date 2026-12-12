"""M5.1: active transfer with conservative full-grammar consensus."""
from itertools import combinations, product
from random import Random
import json

VECTORS=tuple(product((0,1),repeat=5))
def essential(t):
    return all(any(t[i]!=t[i^b] for i in range(4)) for b in (1,2))
TABLES=tuple(t for t in product((0,1),repeat=4) if essential(t))
GRAMMAR=tuple((ss,t) for k in (0,1,2) for ss in combinations(range(5),k)
              for t in product((0,1),repeat=2**k) if k==0 or (k==1 and t[0]!=t[1]) or (k==2 and essential(t)))
PRED={h:tuple(h[1][sum(VECTORS[i][s]<<(len(h[0])-1-j) for j,s in enumerate(h[0]))] for i in range(32)) for h in GRAMMAR}

def transfer(table):
    reverse=(table[0],table[2],table[1],table[3])
    return frozenset(h for h in GRAMMAR if len(h[0])==2 and h[1] in (table,reverse))

def narrow(hs,library): return tuple(h for h in hs if h in library)
def fit(hs,i,y): return tuple(h for h in hs if PRED[h][i]==y)
def choose(hs,lib,pool,mode):
    if mode=='random': return pool[0]
    sub=narrow(hs,lib); other=tuple(h for h in hs if h not in lib)
    def score(i):
        q=sum(PRED[h][i] for h in hs)/len(hs) if hs else .5
        if mode=='transfer' and sub and other:
            p=sum(PRED[h][i] for h in sub)/len(sub)
            r=sum(PRED[h][i] for h in other)/len(other)
            # Prefer disagreement between prior-compatible and alternative families.
            return (abs(p-r),q*(1-q),-i)
        return (0,q*(1-q),-i)
    return max(pool,key=score)

def answer(hs,i):
    ys={PRED[h][i] for h in hs}
    return next(iter(ys)) if len(ys)==1 else None

def run():
    arms=('random_safe','random_unsafe','active_safe','transfer_active_safe','transfer_active_unsafe')
    totals={m:{a:dict(correct=0,wrong=0,abstain=0,source_rejected=0,identified=0) for a in arms} for m in ('related','unrelated')}
    episodes={m:0 for m in totals}
    for s,table in enumerate(TABLES):
        lib=transfer(table)
        for j,target in enumerate(GRAMMAR):
            mode='related' if target in lib else 'unrelated'
            for seed in range(2):
                rng=Random(510021+1000*s+2*j+seed)
                order=list(range(32)); rng.shuffle(order)
                initial,available,hold=order[:4],order[4:16],order[16:]
                episodes[mode]+=1
                for arm in arms:
                    hs=GRAMMAR; pool=available.copy()
                    for i in initial: hs=fit(hs,i,PRED[target][i])
                    policy='random' if arm.startswith('random') else 'transfer' if arm.startswith('transfer') else 'active'
                    for _ in range(4):
                        i=choose(hs,lib,pool,policy); pool.remove(i); hs=fit(hs,i,PRED[target][i])
                    assert target in hs and len(pool)==8
                    sub=narrow(hs,lib); t=totals[mode][arm]
                    t['source_rejected']+=not sub; t['identified']+=len(hs)==1
                    predset=(sub or hs) if arm.endswith('unsafe') else hs
                    for i in hold:
                        p=answer(predset,i); y=PRED[target][i]
                        t['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    for mode,group in totals.items():
        for arm,t in group.items():
            assert sum(t[k] for k in ('correct','wrong','abstain'))==16*episodes[mode]
            if arm.endswith('_safe'): assert t['wrong']==0
    return dict(episodes=episodes,totals=totals,source_tables=len(TABLES),grammar=len(GRAMMAR),target_observations=8,holdout_per_episode=16,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
