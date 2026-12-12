"""M7.6: reuse exact inference witnesses for future-block learning."""
import json
from random import Random
from collections import deque
import numpy as np
from .active_uncertainty import fixture, MODES, models
from .regime_discovery import estimate, admission, bank
from .regime_budget import infer, regime_at, TRIGGER, BUDGET
from .regime_amortization import noise_pattern, HORIZON, CHECKPOINTS, empty
from .regime_context import SEQUENCES
from .regime_recurrence import signature, WINDOW, DISTANCE

ARMS=("adaptive","expanded","original","reuse","sham","external")
PROBES=8

def infer_probes(f, h, archive, baseline=False, *, adaptive=None, probes=()):
    if adaptive is None:
        adaptive = not baseline
    b, truth, _, obs, hold, v = f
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
    pool = list(obs)
    unseen = np.array([i for i in range(64) if i not in pool])
    groups = np.eye(g)[group].T
    checks = 0
    residuals = []
    assert len(set(probes)) == len(probes) <= 8
    for k in range(8):
        q = w @ p
        c = p[:, pool]
        mean = q[pool]
        denom = np.maximum(mean*(1-mean), 1e-15)
        cov = (p[:, unseen].T*w) @ c-q[unseen, None]*mean
        structural = (cov**2).mean(axis=0)/denom
        cv = (groups*w) @ c-(groups@w)[:, None]*mean
        source = (cv**2).sum(axis=0)/denom/2
        util = structural+.10*source
        j = int(np.argmax(util))
        if k < len(probes):
            j = pool.index(int(obs[probes[k]]))
        elif adaptive and util[j] < .0008:
            break
        i = pool.pop(j)
        y = truth[i]
        if k < len(probes):
            residuals.append(int(v[probes[k]]) ^ (7*int(y)))
        w *= p[:, i] if y else 1-p[:, i]
        w /= w.sum()
        p[:, i] = y
        checks += 1
    q = (w @ p)[hold]
    ok = (q >= .5) == truth[hold]
    mass = groups @ w
    unknown = sum(float(v) for v, l in zip(mass, labels) if l == "unknown")
    novel = sum(float(v) for v, l in zip(mass, labels) if l in ("novel", "unknown"))
    switch = sum(float(v) for v, l in zip(mass, labels) if l == "switch")
    return list(zip(np.maximum(q, 1-q).tolist(), ok.astype(int).tolist())), checks, unknown, novel, switch, residuals


def matches(history,j,sig):
    return any(j-t<=WINDOW and np.abs(sig-s).sum()/2<=DISTANCE for t,s in history)

def run(seeds=4):
    episodes=[]
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=786900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([noise_pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archives={a:[] for a in ("original","reuse","external")}
                history={a:deque(maxlen=WINDOW) for a in ("original","reuse")}
                spent=dict.fromkeys(("original","reuse"),0)
                stats={a:empty() for a in ARMS}
                for st in stats.values():
                    st["reused_labels"]=0
                checkpoints={}
                for j,r in enumerate(seq):
                    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                    nr=Random(base*1000+j)
                    cut=(9,15)[seed%2]
                    v=np.array([7*truth[i]^noise_pattern(nr,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f=(b,truth,hist,obs,hold,v)
                    fb=[noise_pattern(nr,regime_at(r,k,32,round(cut*32/24))) for k in range(32)]
                    sig=signature(v)
                    # A past unknown alarm and current observable signature schedule
                    # uniform random probes, independent of individual observed values.
                    request=matches(history["reuse"],j,sig) and spent["reuse"]+PROBES<=BUDGET and len(archives["reuse"])<3
                    probes=Random(base*10000+j+999).sample(range(24),PROBES) if request else []
                    predictions={}
                    for a in ARMS:
                        if a in ("reuse","sham"):
                            p=infer_probes(f,h,archives.get(a,[]),adaptive=True,probes=probes)
                        else:
                            p=(*infer(f,h,archives.get(a,[]),baseline=a=="adaptive",adaptive=True),[])
                        predictions[a]=p
                        res,n,u,nov,sw,residuals=p
                        st=stats[a]
                        st["direct"]+=n; st["n"]+=len(res)
                        st["forced"]+=sum(y for c,y in res)
                        st["answered"]+=sum(c>=.95 for c,y in res)
                        st["wrong"]+=sum(1-y for c,y in res if c>=.95)
                        assert n<=8
                    if predictions["original"][2]>=TRIGGER:
                        if matches(history["original"],j,sig) and spent["original"]+16<=BUDGET:
                            spent["original"]+=16
                            st=stats["original"]; st["calibration"]+=16; st["requests"]+=1
                            st["admitted"]+=int(admission(h,archives["original"],fb[:8],fb[16:24]))
                        history["original"].append((j,sig))
                    if predictions["reuse"][2]>=TRIGGER:
                        history["reuse"].append((j,sig))
                    if request:
                        spent["reuse"]+=PROBES
                        samples=predictions["reuse"][-1]
                        assert samples==predictions["sham"][-1] and len(samples)==PROBES
                        for a in ("reuse","sham"):
                            stats[a]["requests"]+=1
                            stats[a]["reused_labels"]+=PROBES
                        stats["reuse"]["admitted"]+=int(admission(h,archives["reuse"],samples[:4],samples[4:]))
                        st=stats["external"]; st["calibration"]+=8; st["requests"]+=1
                        st["admitted"]+=int(admission(h,archives["external"],fb[:4],fb[16:20]))
                    if j+1 in CHECKPOINTS:
                        checkpoints[str(j+1)]={a:dict(**st,total=st["direct"]+st["calibration"]) for a,st in stats.items()}
                assert all(x<=BUDGET for x in spent.values())
                assert stats["reuse"]["reused_labels"]==stats["sham"]["reused_labels"]==stats["external"]["calibration"]
                assert stats["reuse"]["calibration"]==stats["sham"]["calibration"]==0
                episodes.append(dict(sequence=name,mode=mode,seed=seed,checkpoints=checkpoints))
    def aggregate(es,k,a):
        return {f:sum(e["checkpoints"][str(k)][a][f] for e in es) for f in es[0]["checkpoints"][str(k)][a]}
    def intervals(es,a,b):
        rng=np.random.default_rng(7861)
        strata={}
        for i,e in enumerate(es):
            strata.setdefault((e["sequence"],e["mode"]),[]).append(i)
        idx=np.concatenate([rng.choice(ids,(2000,len(ids)),replace=True) for ids in strata.values()],axis=1)
        def values(arm):
            z=np.array([[e["checkpoints"][str(HORIZON)][arm][f] for f in ("total","forced","answered","wrong","n")] for e in es],dtype=float)[idx].sum(axis=1)
            return np.stack((z[:,0]/len(es),z[:,1]/z[:,4],z[:,2]/z[:,4],z[:,3]/z[:,4]),axis=1)
        d=values(a)-values(b)
        return {f:[float(x) for x in np.quantile(d[:,i],[.025,.5,.975])] for i,f in enumerate(("labels_per_trajectory","forced_accuracy","coverage","wrong_per_query"))}
    groups={"all":episodes,**{s:[e for e in episodes if e["sequence"]==s] for s in SEQUENCES}}
    comparisons=[("reuse",a) for a in ("adaptive","expanded","original","sham","external")]+[("sham","expanded")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,horizon=HORIZON,provider_calls=0,
                history_labels=len(episodes)*192,
                results={s:{str(k):{a:aggregate(es,k,a) for a in ARMS} for k in CHECKPOINTS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
