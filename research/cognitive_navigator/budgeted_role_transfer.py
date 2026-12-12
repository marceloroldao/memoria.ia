"""M5.2: bounded query scoring, exact evidence filtering and consensus."""
from itertools import combinations, permutations, product
from random import Random
import json

N=6
X=tuple(product((0,1),repeat=N))
def essential(t,k):
    return all(any(t[i]!=t[i^(1<<j)] for i in range(len(t))) for j in range(k))
TABLES={k:tuple(t for t in product((0,1),repeat=2**k) if essential(t,k)) for k in range(4)}
G=tuple((ss,t) for k in range(4) for ss in combinations(range(N),k) for t in TABLES[k])
def val(h,x):
    ss,t=h; idx=0
    for s in ss: idx=2*idx+x[s]
    return t[idx]
MASKS=tuple(sum(val(h,x)<<i for i,h in enumerate(G)) for x in X)
ALL=(1<<len(G))-1

def members(mask):
    out=[]
    while mask:
        bit=mask&-mask; out.append(bit.bit_length()-1); mask^=bit
    return out

def permuted(t):
    return {tuple(t[sum(x[p[j]]<<(2-j) for j in range(3))] for x in product((0,1),repeat=3)) for p in permutations(range(3))}

def run():
    arms=('wide','uniform32','memory32')
    stats={m:{a:dict(correct=0,wrong=0,abstain=0,votes=0,identified=0) for a in arms} for m in ('related','unrelated')}
    for episode in range(240):
        rng=Random(527103+episode)
        table=rng.choice(TABLES[3]); family=permuted(table)
        lib=sum(1<<i for i,(ss,t) in enumerate(G) if len(ss)==3 and t in family)
        mode='related' if episode%2==0 else 'unrelated'
        target=rng.choice(members(lib if mode=='related' else ALL^lib))
        order=list(range(len(X))); rng.shuffle(order)
        initial,pool0,hold=order[:4],order[4:36],order[36:]
        for arm in arms:
            hs=ALL; pool=pool0.copy(); rr=Random(81007+episode)
            for x in initial: hs &= MASKS[x] if (MASKS[x]>>target)&1 else ALL^MASKS[x]
            s=stats[mode][arm]
            for _ in range(6):
                count=hs.bit_count()
                if arm=='wide' or count<=32: sample=hs
                else:
                    ids=members(hs)
                    if arm=='memory32':
                        prior=members(hs&lib); chosen=rr.sample(prior,min(16,len(prior)))
                        chosen_set=set(chosen)
                        chosen+=rr.sample([i for i in ids if i not in chosen_set],32-len(chosen))
                    else: chosen=rr.sample(ids,32)
                    sample=sum(1<<i for i in chosen)
                size=sample.bit_count(); s['votes']+=size*len(pool)
                def score(x):
                    ones=(sample&MASKS[x]).bit_count()
                    return (ones*(size-ones),-x)
                x=max(pool,key=score); pool.remove(x)
                hs &= MASKS[x] if (MASKS[x]>>target)&1 else ALL^MASKS[x]
            assert (hs>>target)&1
            s['identified']+=hs.bit_count()==1
            for x in hold:
                yes=hs&MASKS[x]; p=1 if yes==hs else 0 if not yes else None
                y=(MASKS[x]>>target)&1
                s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    for group in stats.values():
        for s in group.values():
            assert s['correct']+s['wrong']+s['abstain']==120*28 and s['wrong']==0
    assert len(G)==4524
    return dict(episodes=240,grammar=len(G),initial_labels=4,active_labels=6,holdout=28,stats=stats,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
