"""Announced reliability shift pilot; trusted reference feedback."""
from random import Random
from math import log
import json

def predict(bits, rates):
    score=sum((2*b-1)*log((1-r)/r) for b,r in zip(bits,rates) if b is not None)
    return int(score>0) if score else None

def run():
    totals={k:[0,0,0] for k in ('equal','learned','oracle','adaptive','frozen_after_shift')}
    for seed in range(100):
        rng=Random(seed+421); rates=[.05,.15,.35,.65,.8]; rng.shuffle(rates)
        errors=[1]*5; counts=[2]*5
        def sample(r):
            y=rng.randrange(2); return y,[None if rng.random()<.1 else y^int(rng.random()<p) for p in r]
        def update(y,bits):
            for i,b in enumerate(bits):
                if b is not None: errors[i]+=int(b!=y); counts[i]+=1
        def estimated(): return [e/n for e,n in zip(errors,counts)]
        def record(k,p,y): totals[k][2 if p is None else int(p!=y)]+=1
        for _ in range(80): update(*sample(rates))
        frozen=estimated()
        for _ in range(100):
            y,b=sample(rates)
            for k,r in [('equal',[.25]*5),('learned',frozen),('oracle',rates)]: record(k,predict(b,r),y)
        shifted=rates[::-1]
        errors[:]=[1]*5; counts[:]=[2]*5
        for _ in range(80): update(*sample(shifted))
        for _ in range(100):
            y,b=sample(shifted)
            record('adaptive',predict(b,estimated()),y)
            record('frozen_after_shift',predict(b,frozen),y)
            update(y,b)
    assert all(sum(v)==10000 for v in totals.values())
    assert totals['learned'][1]<totals['equal'][1]
    assert totals['adaptive'][1]<totals['frozen_after_shift'][1]
    assert predict([None]*5,[.2]*5) is None
    return totals
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
