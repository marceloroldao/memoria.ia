"""M7.6 independent invariant audit for exact-witness reuse."""
from random import Random
import json
import numpy as np
from .active_uncertainty import fixture, MODES
from .regime_budget import infer, pattern
from .regime_discovery import estimate
from .regime_witness_reuse import infer_probes, PROBES

def run():
    rng=Random(78621201)
    h=np.array([estimate([pattern(rng,r) for _ in range(96)]) for r in "AB"])
    archive=[estimate([pattern(rng,"C") for _ in range(32)])]
    cases=0
    verified=0
    for mi,mode in enumerate(MODES):
        for ri,r in enumerate(("A","B","C","switch")):
            for seed in range(4):
                base=78621000+mi*10000+ri*100+seed
                f=fixture(mode,r,base)
                b,truth,hist,obs,hold,v=f
                assert set(obs).isdisjoint(hold)
                for bank in ([],archive):
                    ordinary=infer(f,h,bank,adaptive=True)
                    no_probe=infer_probes(f,h,bank,adaptive=True,probes=())
                    assert no_probe[:-1]==ordinary and no_probe[-1]==[]
                    probes=Random(base+11).sample(range(len(obs)),PROBES)
                    result=infer_probes(f,h,bank,adaptive=True,probes=probes)
                    assert result[1]==PROBES
                    expected=[int(v[i])^(7*int(truth[obs[i]])) for i in probes]
                    assert result[-1]==expected
                    assert all(0<=x<8 for x in expected)
                    # Holdout truth is scoring-only. Counterfactual labels must not
                    # alter any inference confidence, selected probe residual or alarm.
                    modified=truth.copy()
                    modified[hold]^=1
                    alternative=infer_probes((b,modified,hist,obs,hold,v),h,bank,adaptive=True,probes=probes)
                    assert alternative[1:]==result[1:]
                    assert all(c0==c1 and y0+y1==1 for (c0,y0),(c1,y1) in zip(result[0],alternative[0]))
                    # A mutation outside both observed and scored positions is invisible.
                    outside=np.array(sorted(set(range(64))-set(obs)-set(hold)),dtype=int)
                    modified=truth.copy()
                    modified[outside]^=1
                    assert infer_probes((b,modified,hist,obs,hold,v),h,bank,adaptive=True,probes=probes)==result
                    # Verify exact repeatability with the same inputs.
                    assert infer_probes(f,h,bank,adaptive=True,probes=probes)==result
                    cases+=1
                    verified+=PROBES
    return dict(cases=cases,verified_residuals=verified,provider_calls=0,
                invariants=["empty_probe_parity","exact_residual","probe_cost","holdout_isolation","unobserved_isolation","repeatability"])
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
