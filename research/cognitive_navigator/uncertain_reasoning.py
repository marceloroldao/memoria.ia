"""M5.5 matched evidence, noisy labels and out-of-grammar targets."""
from itertools import combinations, permutations, product
from random import Random
import json

X=tuple(product((0,1),repeat=6))
def essential(t,k):
    return all(any(t[i]!=t[i^(1<<j)] for i in range(len(t))) for j in range(k))
T={k:tuple(t for t in product((0,1),repeat=2**k) if essential(t,k)) for k in range(4)}
G=tuple((ss,t) for k in range(4) for ss in combinations(range(6),k) for t in T[k])
def val(h,x):
    ss,t=h; i=0
    for s in ss: i=2*i+x[s]
    return t[i]
MASKS=tuple(sum(val(h,x)<<i for i,h in enumerate(G)) for x in X)
ALL=(1<<len(G))-1
ARMS=('exact','map','selective95','bounded2')

def family(table):
    ts={tuple(table[sum(x[p[j]]<<(2-j) for j in range(3))] for x in product((0,1),repeat=3)) for p in permutations(range(3))}
    return sum(1<<i for i,(ss,t) in enumerate(G) if len(ss)==3 and t in ts)

def layers(rows):
    ls=[ALL]+[0]*len(rows)
    for j,(i,y) in enumerate(rows):
        good=MASKS[i] if y else ALL^MASKS[i]; bad=ALL^good
        ls=[(ls[k]&good)|((ls[k-1]&bad) if k else 0) for k in range(j+2)]+[0]*(len(rows)-j-1)
    assert sum(x.bit_count() for x in ls)==len(G)
    return ls

def consensus(mask,i):
    if not mask: return None
    yes=mask&MASKS[i]
    return 1 if yes==mask else 0 if not yes else None

def posterior(ls,lib):
    # Assumed independent 10% label error, equal family prior mass.
    a=len(G)-lib.bit_count(); b=lib.bit_count()
    groups=[]
    for k,mask in enumerate(ls):
        weight=9**(len(ls)-1-k)
        groups.extend(((mask&lib,a*weight),(mask&(ALL^lib),b*weight)))
    denom=sum(m.bit_count()*w for m,w in groups)
    return groups,denom

def run():
    stats={f'{m}_{noise}':{a:dict(correct=0,wrong=0,abstain=0) for a in ARMS} for m in ('related','unrelated','outside') for noise in (0,2)}
    alarms={m:dict(exact_empty=0,bounded_empty=0) for m in stats}
    cache={}
    for mode in ('related','unrelated','outside'):
        for ep in range(100):
            rng=Random(550217+ep); table=rng.choice(T[3])
            if table not in cache: cache[table]=family(table)
            lib=cache[table]
            if mode=='outside':
                ss=rng.choice(tuple(combinations(range(6),4))); target=(ss,tuple(sum(x)%2 for x in product((0,1),repeat=4)))
            else:
                candidates=[h for i,h in enumerate(G) if bool((lib>>i)&1)==(mode=='related')]; target=rng.choice(candidates)
            order=list(range(64)); rng.shuffle(order); train=order[:16]; hold=order[16:]
            flips=set(rng.sample(train,2))
            for noise in (0,2):
                key=f'{mode}_{noise}'; rows=[(i,val(target,X[i])^int(noise!=0 and i in flips)) for i in train]
                ls=layers(rows); bounded=ls[0]|ls[1]|ls[2]; groups,denom=posterior(ls,lib)
                alarms[key]['exact_empty']+=not ls[0]; alarms[key]['bounded_empty']+=not bounded
                if mode!='outside': assert bounded & (1<<G.index(target))
                for i in hold:
                    y=val(target,X[i]); num=sum((m&MASKS[i]).bit_count()*w for m,w in groups)
                    forced=int(2*num>=denom)
                    selective=forced if 20*max(num,denom-num)>=19*denom else None
                    for a,p in zip(ARMS,(consensus(ls[0],i),forced,selective,consensus(bounded,i))):
                        stats[key][a]['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    for key,g in stats.items():
        assert all(sum(s.values())==4800 for s in g.values())
        if not key.startswith('outside'): assert g['bounded2']['wrong']==0
    assert len(G)==4524
    return dict(episodes=600,grammar=len(G),observed=16,heldout=48,stats=stats,alarms=alarms,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
