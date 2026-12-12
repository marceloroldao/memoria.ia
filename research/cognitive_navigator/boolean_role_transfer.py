"""M5.0: bounded transfer of a learned Boolean relation across sensor roles."""
from itertools import combinations, permutations, product
from random import Random
import json

VECTORS = tuple(product((0, 1), repeat=5))

def essential(t):
    return all(any(t[i] != t[i ^ bit] for i in range(4)) for bit in (1, 2))

GRAMMAR = tuple((ss, t) for k in (0, 1, 2) for ss in combinations(range(5), k)
                for t in product((0, 1), repeat=2**k) if (k == 0 or (k == 1 and t[0]!=t[1]) or (k == 2 and essential(t))))

def value(h, x):
    ss, t = h
    index = 0
    for s in ss: index = 2*index+x[s]
    return t[index]

def fit(hs, rows):
    return tuple(h for h in hs if all(value(h,x)==y for x,y in rows))

def consensus(hs,x):
    ys={value(h,x) for h in hs}
    return next(iter(ys)) if len(ys)==1 else None

def learn_source(rows):
    mapping={}
    for x,y in rows:
        if x in mapping and mapping[x]!=y: raise ValueError('conflicting source')
        mapping[x]=y
    if set(mapping)!=set(product((0,1),repeat=2)): raise ValueError('incomplete source')
    return tuple(mapping[x] for x in sorted(mapping))

def transfer(table):
    return tuple(sorted({(ss,tuple(table[2*b+a] if rev else table[2*a+b] for a,b in product((0,1),repeat=2)))
                        for ss in combinations(range(5),2) for rev in (False,True)}))

def run():
    source_rows=[(x,x[0]^x[1]) for x in product((0,1),repeat=2)]
    table=learn_source(source_rows); library=transfer(table)
    totals={mode:{arm:dict(correct=0,wrong=0,abstain=0) for arm in ('scratch','transfer')} for mode in ('related','unrelated')}
    fallback={mode:0 for mode in totals}; episodes=200
    for mode in totals:
        for seed in range(episodes):
            rng=Random(86701+seed)
            ss=rng.choice(tuple(combinations(range(5),2)))
            target=(ss,table if mode=='related' else (0,0,0,1))
            xs=list(VECTORS); rng.shuffle(xs)
            train=[(x,value(target,x)) for x in xs[:4]]
            challenge=[(x,value(target,x)) for x in xs[4:8]]
            broad=fit(fit(GRAMMAR,train),challenge)
            narrow=fit(fit(library,train),challenge)
            if not narrow: fallback[mode]+=1
            for x in xs[8:]:
                y=value(target,x)
                for arm,hs in [('scratch',broad),('transfer',narrow or broad)]:
                    p=consensus(hs,x); s=totals[mode][arm]
                    s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    assert totals['related']['transfer']['wrong']==0
    assert totals['related']['transfer']['correct']>totals['related']['scratch']['correct']
    assert all(sum(s.values())==episodes*24 for m in totals.values() for s in m.values())
    assert all(m['scratch']['wrong']==0 for m in totals.values())
    assert len(library)==10 and len(GRAMMAR)==112
    try: learn_source(source_rows[:-1])
    except ValueError: pass
    else: raise AssertionError('incomplete source accepted')
    return dict(episodes_per_mode=episodes,source_table=table,grammar=len(GRAMMAR),transferred_candidates=len(library),totals=totals,fallback=fallback,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
