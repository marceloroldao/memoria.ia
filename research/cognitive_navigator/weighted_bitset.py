"""M5.4 exact weighted bitsets; no per-hypothesis scoring enumeration."""
from random import Random
from time import perf_counter
from statistics import median
import json
try:
    from .adaptive_role_budget import G, TABLES, ALL, MASKS, members, library, quota
except ImportError:
    from adaptive_role_budget import G, TABLES, ALL, MASKS, members, library, quota

ARMS=('wide','sample','weighted_equal','weighted_mild')

def fixtures():
    cache={}; rows=[]
    for ep in range(480):
        rng=Random(941037+ep); table=rng.choice(TABLES[3])
        if table not in cache: cache[table]=library(table)
        lib=cache[table]; mode='related' if ep%2==0 else 'unrelated'
        target=rng.choice(members(lib if mode=='related' else ALL^lib))
        order=list(range(64)); rng.shuffle(order)
        rows.append((ep,mode,lib,target,order))
    return rows

def episode(row,arm):
    ep,mode,lib,target,order=row; hs=ALL; pool=order[4:36].copy()
    rr=Random(59021+ep); prior=lib.bit_count(); other=len(G)-prior
    for x in order[:4]: hs &= MASKS[x] if (MASKS[x]>>target)&1 else ALL^MASKS[x]
    for _ in range(6):
        if arm=='sample' and hs.bit_count()>32:
            ids=members(hs); n=quota(hs,lib); p=members(hs&lib)
            chosen=rr.sample(p,min(n,len(p))) if n else []
            seen=set(chosen); chosen+=rr.sample([i for i in ids if i not in seen],32-len(chosen))
            sample=sum(1<<i for i in chosen)
        else: sample=hs
        size=sample.bit_count()
        if arm.startswith('weighted'):
            # Per-hypothesis integer weights encode source mass 1/2 or 1/5.
            a=other; b=prior*(4 if arm=='weighted_mild' else 1)
            left=hs&lib; right=hs^left
            total=a*left.bit_count()+b*right.bit_count()
            def score(x):
                ones=a*(left&MASKS[x]).bit_count()+b*(right&MASKS[x]).bit_count()
                return (ones*(total-ones),-x)
        else:
            def score(x):
                ones=(sample&MASKS[x]).bit_count(); return (ones*(size-ones),-x)
        x=max(pool,key=score); pool.remove(x)
        hs &= MASKS[x] if (MASKS[x]>>target)&1 else ALL^MASKS[x]
    assert (hs>>target)&1
    result=dict(correct=0,wrong=0,abstain=0,identified=int(hs.bit_count()==1))
    for x in order[36:]:
        yes=hs&MASKS[x]; p=1 if yes==hs else 0 if not yes else None
        y=(MASKS[x]>>target)&1
        result['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    return result

def run():
    rows=fixtures(); timings={a:[] for a in ARMS}; reference=None
    for repeat in range(3):
        stats={m:{a:dict(correct=0,wrong=0,abstain=0,identified=0) for a in ARMS} for m in ('related','unrelated')}
        for arm in ARMS[repeat:]+ARMS[:repeat]:
            start=perf_counter()
            for row in rows:
                result=episode(row,arm); s=stats[row[1]][arm]
                for k,v in result.items(): s[k]+=v
            timings[arm].append(perf_counter()-start)
        if reference is None: reference=stats
        else: assert stats==reference
    for group in reference.values():
        for s in group.values(): assert s['wrong']==0 and s['correct']+s['abstain']==6720
    return dict(episodes=480,grammar=len(G),target_labels=10,holdout=28,stats=reference,provider_calls=0),dict(seconds=timings,median_seconds={a:median(t) for a,t in timings.items()})

if __name__=='__main__':
    r,t=run(); print(json.dumps(r,sort_keys=True)); print(json.dumps(t,sort_keys=True))
