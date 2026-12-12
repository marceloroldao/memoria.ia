"""M5.6 bounded Boolean expansion with independent witness queries."""
from itertools import combinations, product
from random import Random
import json

X=tuple(product((0,1),repeat=6))
BUDGET=3
SIZES=(3,4)
PROJ={k:tuple(tuple(sum(x[s]<<(k-1-j) for j,s in enumerate(ss)) for x in X)
              for ss in combinations(range(6),k)) for k in SIZES}


def feasible(rows,k):
    """Symbolic feasible truth tables: each cell has independent mismatch cost.

    For a given projection, a value is possible iff fixing it and minimizing all
    other cell costs is within the total error budget. No table enumeration.
    """
    out=[]
    for proj in PROJ[k]:
        zero=[0]*(1<<k); one=zero.copy()
        for i,y in rows:
            cell=proj[i]; zero[cell]+=y; one[cell]+=1-y
        minimum=sum(map(min,zero,one))
        if minimum>BUDGET: continue
        slack=BUDGET-minimum
        allowed=tuple((1 if a-min(a,b)<=slack else 0)|(2 if b-min(a,b)<=slack else 0)
                      for a,b in zip(zero,one))
        out.append((proj,allowed))
    return out


def predict(families,i):
    mask=0
    for proj,a in families:
        mask|=a[proj[i]]
        if mask==3: return None
    return 0 if mask==1 else 1 if mask==2 else None


def votes(families,i):
    # One vote per projection, split equally if both values remain possible.
    return sum((0,0,2,1)[a[p[i]]] for p,a in families)


def choose(rows,pool):
    base=feasible(rows,3); wide=feasible(rows,4)
    def score(i):
        b,w=votes(base,i),votes(wide,i); nb,nw=len(base),len(wide)
        # Prefer distinguishing base and expanded predictions; then ambiguity.
        return (abs(b*nw-w*nb) if nb and nw else 0,w*(2*nw-w),-i)
    return max(pool,key=score)


def fixture(mode,seed):
    rng=Random(681213+seed); k={'known':3,'novel':4,'outside':5}[mode]
    ss=rng.sample(range(6),k)
    def label(x):
        v=[x[s] for s in ss]
        if mode=='novel' and seed%2: return v[0]^v[1]^(v[2]&v[3])
        if mode=='known' and seed%2: return v[0]^(v[1]&v[2])
        return sum(v)%2
    truth=[label(x) for x in X]; order=list(range(64)); rng.shuffle(order)
    initial,pool,hold=order[:24],order[24:44],order[44:]
    flips=set(rng.sample(initial,2)); witnesses={i:[truth[i]^int(rng.random()<.1) for _ in range(3)] for i in pool}
    return truth,initial,pool,hold,flips,witnesses


def run():
    arms=('fixed3','conditional4','always4'); policies=('random','diagnostic')
    stats={}; diagnostics={}
    for mode in ('known','novel','outside'):
        for noise in (0,2):
            for policy in policies:
                key=f'{mode}_{noise}_{policy}'
                totals={a:dict(correct=0,wrong=0,abstain=0) for a in arms}; stats[key]=totals
                d=dict(base_empty=0,expanded_empty=0,budget_exceeded=0,majority_errors=0); diagnostics[key]=d
                for seed in range(80):
                    truth,initial,pool,hold,flips,witnesses=fixture(mode,seed)
                    rows=[(i,truth[i]^int(noise and i in flips)) for i in initial]
                    for _ in range(12):
                        i=pool[0] if policy=='random' else choose(rows,pool); pool.remove(i)
                        y=int(sum(witnesses[i])>=2) if noise else truth[i]
                        rows.append((i,y))
                    errors=sum(y!=truth[i] for i,y in rows)
                    d['majority_errors']+=errors-noise; d['budget_exceeded']+=errors>BUDGET
                    base=feasible(rows,3); wide=feasible(rows,4)
                    d['base_empty']+=not base; d['expanded_empty']+=not wide
                    assert not base or wide
                    for a,fs in zip(arms,(base,base or wide,wide)):
                        for i in hold:
                            p=predict(fs,i); y=truth[i]; totals[a]['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
                            if a=='always4' and mode!='outside' and errors<=BUDGET: assert p is None or p==y
                assert all(sum(v.values())==1600 for v in totals.values())
    return dict(episodes=480,policy_episodes=480,initial=24,fresh_queries=12,witnesses_per_query=3,holdout=20,budget=BUDGET,stats=stats,diagnostics=diagnostics,provider_calls=0)


def codec_gate():
    # Compare symbolic projection with exhaustive tables for a 3-input projection.
    rng=Random(613); p=PROJ[3][0]
    for _ in range(24):
        rows=[(i,rng.randrange(2)) for i in rng.sample(range(64),12)]
        valid=[t for t in product((0,1),repeat=8) if sum(t[p[i]]!=y for i,y in rows)<=BUDGET]
        actual=next((a for proj,a in feasible(rows,3) if proj==p),None)
        expected=tuple(sum(1<<v for v in {t[j] for t in valid}) for j in range(8)) if valid else None
        assert actual==expected

if __name__=='__main__':
    codec_gate(); print(json.dumps(run(),sort_keys=True))
