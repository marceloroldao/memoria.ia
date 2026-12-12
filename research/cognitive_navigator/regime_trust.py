"""M7.9: conservative output trust with same-witness counterfactual replay."""
import json
from random import Random
from collections import deque
import numpy as np
from .active_uncertainty import fixture, MODES, models
from .regime_discovery import estimate, admission, bank
from .regime_budget import regime_at, TRIGGER, BUDGET
from .regime_amortization import noise_pattern, HORIZON
from .regime_context import SEQUENCES
from .regime_recurrence import signature, WINDOW, DISTANCE
from .regime_witness_reuse import matches

ARMS=("expanded","learned","replay","guard","blend")
TTL=12

def infer_trace(f, h, archive, *, policy='passive', probes=(), replay=None):
    baseline=False
    adaptive=True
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
    positions = []
    trace = []
    assert len(set(probes)) == len(probes) <= 8
    if replay is not None:
        assert not probes and len(replay)<=8
        assert len({i for i,_ in replay})==len(replay)
        assert all(i in pool and y in (0,1) for i,y in replay)
    for k in range(8 if replay is None else len(replay)):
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
        collect=k<len(probes)
        if replay is not None:
            j=pool.index(replay[k][0])
        elif util[j]<.0008:
            break
        i=pool.pop(j)
        y=int(truth[i]) if replay is None else int(replay[k][1])
        assert y in (0,1)
        trace.append((int(i),y))
        if collect:
            pos=int(np.flatnonzero(obs==i)[0])
            positions.append(pos)
            residuals.append(int(v[pos])^(7*int(y)))
        w *= p[:, i] if y else 1-p[:, i]
        w /= w.sum()
        p[:, i] = y
        checks += 1
    q = (w @ p)[hold]

    mass = groups @ w
    unknown = sum(float(v) for v, l in zip(mass, labels) if l == "unknown")
    novel = sum(float(v) for v, l in zip(mass, labels) if l in ("novel", "unknown"))
    switch = sum(float(v) for v, l in zip(mass, labels) if l == "switch")
    return q, checks, unknown, residuals, trace




def probabilities(q,p):
    # On agreement use the weaker confidence; on disagreement abstain at any
    # threshold > .5, preserving learned direction only for forced scoring.
    agree=(q>=.5)==(p>=.5)
    confidence=np.where(agree,np.minimum(np.maximum(q,1-q),np.maximum(p,1-p)),.5)
    return np.where(q>=.5,confidence,1-confidence),agree,confidence

def scores(q,y,direction=None,confidence=None):
    if direction is None: direction=q>=.5
    if confidence is None: confidence=np.maximum(q,1-q)
    correct=direction==y
    answer=confidence>=.95
    clipped=np.clip(q,1e-12,1-1e-12)
    return dict(n=len(y),forced=int(correct.sum()),answered=int(answer.sum()),wrong=int((answer&~correct).sum()),
                brier=float(np.sum((q-y)**2)),logloss=float(-np.sum(y*np.log(clipped)+(1-y)*np.log(1-clipped))))

def run(seeds=4):
    episodes=[]
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=819900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([noise_pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archive=[]; history=deque(maxlen=WINDOW); buffer=[]
                spent=0; expired=0; partial=0; attempts=0; admitted=0
                stats={a:dict(n=0,forced=0,answered=0,wrong=0,brier=0.,logloss=0.,direct=0) for a in ARMS}
                rows={a:[] for a in ARMS}
                disagreements=0
                for j,r in enumerate(seq):
                    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                    nr=Random(base*1000+j); cut=(9,15)[seed%2]
                    v=np.array([7*truth[i]^noise_pattern(nr,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f=(b,truth,hist,obs,hold,v); sig=signature(v)
                    request=matches(history,j,sig) and spent+2<=BUDGET and len(archive)<3
                    probes=(0,1) if request else ()
                    q,n,u,residuals,trace=infer_trace(f,h,archive,probes=probes)
                    e,en,_,_,_=infer_trace(f,h,[])
                    p,pn,_,_,replayed=infer_trace((b,None,hist,obs,hold,v),h,[],replay=trace)
                    assert pn==n and replayed==trace
                    # Replay acquires no labels; it consumes only witnessed (index,value).
                    guard,agree,gconf=probabilities(q,p)
                    blend=(q+p)/2
                    disagreements+=int((~agree).sum())
                    if not archive:
                        assert np.array_equal(q,p) and np.array_equal(q,e) and n==en
                    y=truth[hold]
                    for a,z,cost in (("expanded",e,en),("learned",q,n),("replay",p,n),("guard",guard,n),("blend",blend,n)):
                        direction=q>=.5 if a=="guard" else z>=.5
                        confidence=gconf if a=="guard" else np.maximum(z,1-z)
                        sc=scores(z,y,direction,confidence)
                        for k,value in sc.items(): stats[a][k]+=value
                        stats[a]["direct"]+=cost
                        rows[a].extend(zip(confidence.tolist(),(direction==y).astype(int).tolist()))
                    if u>=TRIGGER: history.append((j,sig))
                    live=[]
                    for t,s,values in buffer:
                        if j-t>TTL: expired+=len(values)
                        else: live.append((t,s,values))
                    buffer=live
                    if residuals:
                        spent+=len(residuals)
                        if len(residuals)<2: partial+=len(residuals)
                        else:
                            buffer.append((j,sig,residuals))
                            eligible=[i for i,(_,s,_) in enumerate(buffer) if np.abs(sig-s).sum()/2<=DISTANCE]
                            if len(eligible)>=4:
                                chosen=eligible[:4]; group=[buffer[i] for i in chosen]
                                assert group[1][0]<group[2][0]
                                attempts+=1
                                admitted+=int(admission(h,archive,group[0][2]+group[1][2],group[2][2]+group[3][2]))
                                buffer=[x for i,x in enumerate(buffer) if i not in chosen]
                    assert spent<=BUDGET and spent==8*attempts+expired+partial+sum(len(x[2]) for x in buffer)
                episodes.append(dict(sequence=name,mode=mode,seed=seed,arms=stats,rows=rows,disagreements=disagreements,admitted=admitted,reused=spent))
    def aggregate(es,a):
        st={k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]}
        # Retrospective fixed 65% coverage, per trajectory; use stable tie order.
        # Include only confidence strictly > .5; report actual count if insufficient.
        selected=[]
        for e in es:
            data=e["rows"][a]; limit=int(.65*len(data))
            ranked=sorted((x for x in data if x[0]>.5),key=lambda x:-x[0])[:limit]
            selected.extend(ranked)
        st["matched65_answered"]=len(selected); st["matched65_wrong"]=sum(1-y for _,y in selected)
        return st
    def intervals(es,a,b):
        rng=np.random.default_rng(8191); strata={}
        for i,e in enumerate(es): strata.setdefault((e["sequence"],e["mode"]),[]).append(i)
        idx=np.concatenate([rng.choice(ids,(2000,len(ids)),replace=True) for ids in strata.values()],axis=1)
        def values(arm):
            z=np.array([[e["arms"][arm][k] for k in ("direct","forced","answered","wrong","brier","logloss","n")] for e in es],dtype=float)[idx].sum(axis=1)
            return np.stack((z[:,0]/len(es),z[:,1]/z[:,6],z[:,2]/z[:,6],z[:,3]/z[:,6],z[:,4]/z[:,6],z[:,5]/z[:,6]),axis=1)
        d=values(a)-values(b)
        return {f:[float(x) for x in np.quantile(d[:,i],[.025,.5,.975])] for i,f in enumerate(("labels_per_trajectory","forced_accuracy","coverage","wrong_per_query","brier","logloss"))}
    groups={"all":episodes,**{s:[e for e in episodes if e["sequence"]==s] for s in SEQUENCES}}
    comparisons=[("learned","expanded"),("replay","learned"),("guard","learned"),("guard","expanded"),("blend","learned"),("blend","expanded")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,provider_calls=0,extra_replay_labels=0,
                results={s:{a:aggregate(es,a) for a in ARMS} for s,es in groups.items()},
                diagnostics={s:{k:sum(e[k] for e in es) for k in ("disagreements","admitted","reused")} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
