"""M7.9 replay regression: no truth access, exact trace accounting and parity."""
import json
from random import Random
import numpy as np
from .active_uncertainty import fixture, MODES
from .regime_budget import infer, pattern
from .regime_discovery import estimate
from .regime_trust import infer_trace, probabilities

def run():
    rng=Random(81921201)
    h=np.array([estimate([pattern(rng,r) for _ in range(96)]) for r in "AB"])
    arch=[estimate([pattern(rng,"C") for _ in range(32)])]
    cases=0; checks=0; disagreement=0; nonempty=0
    for mi,mode in enumerate(MODES):
        for ri,r in enumerate(("A","B","C","switch")):
            for seed in range(4):
                f=fixture(mode,r,81921000+mi*10000+ri*100+seed)
                b,truth,hist,obs,hold,v=f
                for archive in ([],arch):
                    q,n,u,residuals,trace=infer_trace(f,h,archive,probes=(0,1))
                    assert len(trace)==n<=8 and len({i for i,_ in trace})==n
                    assert all(i in obs and i not in hold and y==truth[i] for i,y in trace)
                    assert residuals==[int(v[np.flatnonzero(obs==i)[0]])^(7*y) for i,y in trace[:2]]
                    p,pn,_,_,replayed=infer_trace((b,None,hist,obs,hold,v),h,[],replay=trace)
                    assert pn==n and replayed==trace
                    mutated=1-truth
                    p2,n2,_,_,trace2=infer_trace((b,mutated,hist,obs,hold,v),h,[],replay=trace)
                    assert np.array_equal(p,p2) and n2==pn and trace2==trace
                    ordinary=infer(f,h,archive,adaptive=True)
                    expected=list(zip(np.maximum(q,1-q).tolist(),((q>=.5)==truth[hold]).astype(int).tolist()))
                    assert ordinary[0]==expected and ordinary[1]==n and ordinary[2]==u
                    if not archive:
                        assert np.array_equal(q,p)
                    g,agree,conf=probabilities(q,p)
                    assert np.all(conf<=np.maximum(q,1-q))
                    assert np.all(conf<=np.maximum(p,1-p))
                    assert np.all(conf[~agree]==.5) and np.all(g[~agree]==.5)
                    disagreement+=int((~agree).sum())
                    cases+=1; checks+=n; nonempty+=int(n>0)
    assert nonempty>0 and checks>0
    # Explicit divergent and concordant cases, independent of benchmark prevalence.
    _,agree,conf=probabilities(np.array([.99,.01,.97,.02]),np.array([.01,.99,.96,.04]))
    assert agree.tolist()==[False,False,True,True]
    assert np.allclose(conf,[.5,.5,.96,.96])
    return dict(cases=cases,checks=checks,nonempty=nonempty,disagreement=disagreement,provider_calls=0)
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
