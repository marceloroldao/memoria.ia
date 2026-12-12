"""M7.8: collect learning witnesses only when verification is warranted."""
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
from .regime_witness_reuse import infer_probes, matches

ARMS=("adaptive","expanded","forced","opportunistic","passive","sham")
LEARN=("forced","opportunistic","passive")
PROBES=2
TTL=12

def infer_witness(f, h, archive, *, policy, probes=()):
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
        collect=k<len(probes)
        if policy!='forced' or not collect:
            if util[j]<.0008:
                break
        if collect and policy!='passive':
            j=pool.index(int(obs[probes[k]]))
        i=pool.pop(j)
        y=truth[i]
        if collect:
            pos=int(np.flatnonzero(obs==i)[0])
            positions.append(pos)
            residuals.append(int(v[pos])^(7*int(y)))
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
    return list(zip(np.maximum(q, 1-q).tolist(), ok.astype(int).tolist())), checks, unknown, novel, switch, residuals, positions



def run(seeds=4):
    episodes=[]
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=808900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([noise_pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archives={a:[] for a in LEARN}
                histories={a:deque(maxlen=WINDOW) for a in archives}
                buffers={a:[] for a in LEARN}
                spent=dict.fromkeys(archives,0)
                stats={a:empty() for a in ARMS}
                for st in stats.values():
                    st.update(reused_labels=0,expired_labels=0,admission_attempts=0,pending_labels=0,partial_labels=0,scheduled=0)
                checkpoints={}
                for j,r in enumerate(seq):
                    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                    nr=Random(base*1000+j)
                    cut=(9,15)[seed%2]
                    v=np.array([7*truth[i]^noise_pattern(nr,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f=(b,truth,hist,obs,hold,v)
                    sig=signature(v)
                    schedules={}
                    random_order=Random(base*10000+j+999).sample(range(24),8)
                    for a in archives:
                        k=PROBES
                        request=matches(histories[a],j,sig) and spent[a]+k<=BUDGET and len(archives[a])<3
                        schedules[a]=random_order[:k] if request else []
                    predictions={}
                    for a in ARMS:
                        probes=predictions["opportunistic"][-1] if a=="sham" else schedules.get(a,[])
                        p=infer_witness(f,h,archives.get(a,[]),policy="forced" if a=="sham" else a,probes=probes) if a in LEARN or a=="sham" else (*infer(f,h,[],baseline=a=="adaptive",adaptive=True),[],[])
                        predictions[a]=p
                        res,n,u,nov,sw,residuals,positions=p
                        st=stats[a]
                        st["direct"]+=n; st["n"]+=len(res)
                        st["forced"]+=sum(y for c,y in res)
                        st["answered"]+=sum(c>=.95 for c,y in res)
                        st["wrong"]+=sum(1-y for c,y in res if c>=.95)
                        assert len(residuals)==len(positions)<=len(probes) and len(residuals)<=n<=8
                        st["scheduled"]+=int(bool(probes))
                    assert predictions["opportunistic"][-2:]==predictions["sham"][-2:]
                    for a in archives:
                        if predictions[a][2]>=TRIGGER:
                            histories[a].append((j,sig))
                        st=stats[a]
                        samples=predictions[a][-2]
                        if a in buffers:
                            live=[]
                            for t,s,values in buffers[a]:
                                if j-t>TTL:
                                    st["expired_labels"]+=len(values)
                                else:
                                    live.append((t,s,values))
                            buffers[a]=live
                        if samples:
                            spent[a]+=len(samples)
                            st["requests"]+=1; st["reused_labels"]+=len(samples)
                            if a=="opportunistic":
                                stats["sham"]["requests"]+=1
                                stats["sham"]["reused_labels"]+=len(samples)
                            if len(samples)<PROBES:
                                st["partial_labels"]+=len(samples)
                            else:
                                # Keep separate cohorts by observed complement-invariant
                                # signatures; pooled control ignores similarity here.
                                buffers[a].append((j,sig,samples))
                                eligible=[i for i,(t,s,values) in enumerate(buffers[a]) if np.abs(sig-s).sum()/2<=DISTANCE]
                                if len(eligible)>=4:
                                    chosen=eligible[:4]
                                    group=[buffers[a][i] for i in chosen]
                                    assert len({x[0] for x in group})==4
                                    fit=group[0][2]+group[1][2]
                                    challenge=group[2][2]+group[3][2]
                                    assert group[1][0]<group[2][0] and len(fit)==len(challenge)==4
                                    st["admission_attempts"]+=1
                                    st["admitted"]+=int(admission(h,archives[a],fit,challenge))
                                    buffers[a]=[x for i,x in enumerate(buffers[a]) if i not in chosen]
                        if a in buffers:
                            st["pending_labels"]=sum(len(x[2]) for x in buffers[a])
                            assert st["reused_labels"]==8*st["admission_attempts"]+st["expired_labels"]+st["pending_labels"]+st["partial_labels"]
                        else:
                            assert st["reused_labels"]==8*st["admission_attempts"]
                    if j+1 in CHECKPOINTS:
                        checkpoints[str(j+1)]={a:dict(**st,total=st["direct"]+st["calibration"]) for a,st in stats.items()}
                assert all(x<=BUDGET for x in spent.values())
                assert stats["opportunistic"]["reused_labels"]==stats["sham"]["reused_labels"]
                assert all(st["calibration"]==0 for st in stats.values())
                episodes.append(dict(sequence=name,mode=mode,seed=seed,checkpoints=checkpoints))
    def aggregate(es,k,a):
        return {f:sum(e["checkpoints"][str(k)][a][f] for e in es) for f in es[0]["checkpoints"][str(k)][a]}
    def intervals(es,a,b):
        rng=np.random.default_rng(8081)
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
    comparisons=[("opportunistic",a) for a in ("adaptive","expanded","forced","sham","passive")]+[("passive","expanded"),("forced","expanded")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,horizon=HORIZON,provider_calls=0,
                history_labels=len(episodes)*192,
                results={s:{str(k):{a:aggregate(es,k,a) for a in ARMS} for k in CHECKPOINTS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
