"""M8.2: exact same-witness replay without unused utility calculations."""
import numpy as np
from .active_uncertainty import models
from .regime_discovery import bank

def replay_exact(b,h,obs,hold,v,trace):
    # Replay has no truth argument and cannot acquire additional witnesses.
    assert len(trace)<=8
    assert len({i for i,_ in trace})==len(trace)
    observed=set(obs)
    assert all(i in observed and y in (0,1) for i,y in trace)
    archive=[]
    baseline=False
    channels, prior, labels = bank(h, archive, not baseline)
    p, w = models(b)
    n, g = len(w), len(prior)
    p = np.tile(p, (g, 1))
    lp = np.log(np.concatenate([w*t for t in prior]))
    group = np.repeat(np.arange(g), n)
    js = np.arange(24)[None, :]
    a = channels[group[:, None], js, v[None, :]]
    z = channels[group[:, None], js, (v ^ 7)[None, :]]
    t = p[:, obs]
    den = (1-t)*a+t*z
    lp += np.log(den).sum(axis=1)
    p[:, obs] = t*z/den
    w = np.exp(lp-lp.max())
    w /= w.sum()
    for i,y in trace:
        # Match the reference arithmetic and sequential normalization exactly.
        w *= p[:, i] if y else 1-p[:, i]
        w /= w.sum()
        p[:, i] = y
    q=(w @ p)[hold]
    groups=np.eye(g)[group].T
    mass=groups @ w
    unknown=sum(float(value) for value,label in zip(mass,labels) if label=="unknown")
    return q,len(trace),unknown,[],[(int(i),int(y)) for i,y in trace]
