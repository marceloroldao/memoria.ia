"""M7.7: gradual accumulation of randomized exact witnesses across blocks."""
import json
from random import Random
from collections import deque
import numpy as np
from .active_uncertainty import fixture, MODES
from .regime_discovery import estimate, admission
from .regime_budget import infer, regime_at, TRIGGER, BUDGET
from .regime_amortization import noise_pattern, HORIZON, CHECKPOINTS, empty
from .regime_context import SEQUENCES
from .regime_recurrence import signature, WINDOW, DISTANCE
from .regime_witness_reuse import infer_probes, matches

ARMS=("adaptive","expanded","single","gradual","sham","pooled")
PROBES=2
TTL=12

def run(seeds=4):
    episodes=[]
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=797900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([noise_pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archives={a:[] for a in ("single","gradual","pooled")}
                histories={a:deque(maxlen=WINDOW) for a in archives}
                buffers={a:[] for a in ("gradual","pooled")}
                spent=dict.fromkeys(archives,0)
                stats={a:empty() for a in ARMS}
                for st in stats.values():
                    st.update(reused_labels=0,expired_labels=0,admission_attempts=0,pending_labels=0)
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
                        k=8 if a=="single" else PROBES
                        request=matches(histories[a],j,sig) and spent[a]+k<=BUDGET and len(archives[a])<3
                        schedules[a]=random_order[:k] if request else []
                    schedules["sham"]=schedules["gradual"]
                    predictions={}
                    for a in ARMS:
                        probes=schedules.get(a,[])
                        p=infer_probes(f,h,archives.get(a,[]),adaptive=True,probes=probes) if a in schedules else (*infer(f,h,[],baseline=a=="adaptive",adaptive=True),[])
                        predictions[a]=p
                        res,n,u,nov,sw,residuals=p
                        st=stats[a]
                        st["direct"]+=n; st["n"]+=len(res)
                        st["forced"]+=sum(y for c,y in res)
                        st["answered"]+=sum(c>=.95 for c,y in res)
                        st["wrong"]+=sum(1-y for c,y in res if c>=.95)
                        assert len(residuals)==len(probes)<=n<=8
                    assert predictions["gradual"][-1]==predictions["sham"][-1]
                    for a in archives:
                        if predictions[a][2]>=TRIGGER:
                            histories[a].append((j,sig))
                        st=stats[a]
                        samples=predictions[a][-1]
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
                            if a=="gradual":
                                stats["sham"]["requests"]+=1
                                stats["sham"]["reused_labels"]+=len(samples)
                            if a=="single":
                                st["admission_attempts"]+=1
                                st["admitted"]+=int(admission(h,archives[a],samples[:4],samples[4:]))
                            else:
                                # Keep separate cohorts by observed complement-invariant
                                # signatures; pooled control ignores similarity here.
                                buffers[a].append((j,sig,samples))
                                eligible=[i for i,(t,s,values) in enumerate(buffers[a]) if a=="pooled" or np.abs(sig-s).sum()/2<=DISTANCE]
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
                            assert st["reused_labels"]==8*st["admission_attempts"]+st["expired_labels"]+st["pending_labels"]
                        else:
                            assert st["reused_labels"]==8*st["admission_attempts"]
                    if j+1 in CHECKPOINTS:
                        checkpoints[str(j+1)]={a:dict(**st,total=st["direct"]+st["calibration"]) for a,st in stats.items()}
                assert all(x<=BUDGET for x in spent.values())
                assert stats["gradual"]["reused_labels"]==stats["sham"]["reused_labels"]
                assert all(st["calibration"]==0 for st in stats.values())
                episodes.append(dict(sequence=name,mode=mode,seed=seed,checkpoints=checkpoints))
    def aggregate(es,k,a):
        return {f:sum(e["checkpoints"][str(k)][a][f] for e in es) for f in es[0]["checkpoints"][str(k)][a]}
    def intervals(es,a,b):
        rng=np.random.default_rng(7971)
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
    comparisons=[("gradual",a) for a in ("adaptive","expanded","single","sham","pooled")]+[("single","expanded"),("sham","expanded")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,horizon=HORIZON,provider_calls=0,
                history_labels=len(episodes)*192,
                results={s:{str(k):{a:aggregate(es,k,a) for a in ARMS} for k in CHECKPOINTS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
