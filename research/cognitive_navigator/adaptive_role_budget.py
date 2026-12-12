"""M5.3: evidence-conditioned allocation, with full-set consensus."""
from itertools import combinations, permutations, product
from random import Random
from time import perf_counter
import json

X=tuple(product((0,1),repeat=6))
def essential(t,k):
    return all(any(t[i]!=t[i^(1<<j)] for i in range(len(t))) for j in range(k))
TABLES={k:tuple(t for t in product((0,1),repeat=2**k) if essential(t,k)) for k in range(4)}
G=tuple((ss,t) for k in range(4) for ss in combinations(range(6),k) for t in TABLES[k])
def val(h,x):
    ss,t=h; i=0
    for s in ss: i=2*i+x[s]
    return t[i]
MASKS=tuple(sum(val(h,x)<<i for i,h in enumerate(G)) for x in X)
ALL=(1<<len(G))-1

def members(mask):
    out=[]
    while mask:
        b=mask&-mask; out.append(b.bit_length()-1); mask^=b
    return out

def library(table):
    family={tuple(table[sum(x[p[j]]<<(2-j) for j in range(3))] for x in product((0,1),repeat=3)) for p in permutations(range(3))}
    return sum(1<<i for i,(ss,t) in enumerate(G) if len(ss)==3 and t in family)

def quota(hs,lib):
    # Equal prior mass for the source family and its complement; exact likelihood
    # under uniform hypotheses within each family. Reserve at least 8 exploration slots.
    a=(hs&lib).bit_count()* (ALL^lib).bit_count()
    b=(hs& (ALL^lib)).bit_count()*lib.bit_count()
    return min(24,(32*a+(a+b)//2)//(a+b)) if a+b else 0

def run():
    arms=('wide','uniform32','fixed16','adaptive')
    stats={m:{a:dict(correct=0,wrong=0,abstain=0,votes=0,reserved=0,identified=0) for a in arms} for m in ('related','unrelated')}
    timing={a:0. for a in arms}
    for ep in range(480):
        rng=Random(861031+ep)
        lib=library(rng.choice(TABLES[3])); mode='related' if ep%2==0 else 'unrelated'
        target=rng.choice(members(lib if mode=='related' else ALL^lib))
        order=list(range(64)); rng.shuffle(order)
        initial,pool0,hold=order[:4],order[4:36],order[36:]
        for arm in arms:
            start=perf_counter(); hs=ALL; pool=pool0.copy(); rr=Random(62911+ep)
            for x in initial: hs &= MASKS[x] if (MASKS[x]>>target)&1 else ALL^MASKS[x]
            s=stats[mode][arm]
            for _ in range(6):
                count=hs.bit_count()
                if arm=='wide' or count<=32: sample=hs
                else:
                    ids=members(hs)
                    n=quota(hs,lib) if arm=='adaptive' else 16 if arm=='fixed16' else 0
                    prior=members(hs&lib) if n else []
                    chosen=rr.sample(prior,min(n,len(prior))) if n else []
                    s['reserved']+=len(chosen)
                    if chosen:
                        seen=set(chosen); chosen+=rr.sample([i for i in ids if i not in seen],32-len(chosen))
                    else: chosen=rr.sample(ids,32)
                    sample=sum(1<<i for i in chosen)
                size=sample.bit_count(); s['votes']+=size*len(pool)
                def score(x):
                    ones=(sample&MASKS[x]).bit_count(); return (ones*(size-ones),-x)
                x=max(pool,key=score); pool.remove(x)
                hs &= MASKS[x] if (MASKS[x]>>target)&1 else ALL^MASKS[x]
            assert (hs>>target)&1
            s['identified']+=hs.bit_count()==1
            for x in hold:
                yes=hs&MASKS[x]; p=1 if yes==hs else 0 if not yes else None
                y=(MASKS[x]>>target)&1
                s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
            timing[arm]+=perf_counter()-start
    for group in stats.values():
        for s in group.values(): assert s['correct']+s['wrong']+s['abstain']==240*28 and s['wrong']==0
    lib=library(TABLES[3][0]); assert quota(ALL,lib)==16 and quota(ALL^lib,lib)==0 and quota(lib,lib)==24
    return dict(episodes=480,grammar=len(G),initial_labels=4,active_labels=6,holdout=28,stats=stats,provider_calls=0),timing

if __name__=='__main__':
    r,t=run(); print(json.dumps(r,sort_keys=True)); print(json.dumps({'online_seconds':t},sort_keys=True))
