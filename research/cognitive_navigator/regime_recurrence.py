"""M7.4: recurrence-gated and smaller-batch calibration (factorial pilot)."""
import json
from random import Random
from collections import deque
import numpy as np
from .active_uncertainty import fixture, MODES
from .regime_discovery import estimate, admission
from .regime_budget import infer, regime_at, TRIGGER, BUDGET
from .regime_amortization import noise_pattern, SEQUENCES, HORIZON, CHECKPOINTS, empty

POLICIES={"original":(False,32),"small":(False,16),"recurrent":(True,32),"recurrent_small":(True,16)}
ARMS=("adaptive","expanded",*POLICIES)
# Fixed before evaluation. Complement-invariant observable triple signatures,
# no true labels, regime identifiers or holdout membership used for gating.
WINDOW=8
DISTANCE=.20

def signature(v):
    x=np.minimum(v,v^7)
    return np.bincount(x,minlength=4)/len(x)

def run(seeds=4):
    episodes=[]
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=764900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([noise_pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archives={a:[] for a in POLICIES}
                history={a:deque(maxlen=WINDOW) for a in POLICIES}
                spent=dict.fromkeys(POLICIES,0)
                stats={a:empty() for a in ARMS}
                for st in stats.values():
                    st.update(unknown_alarms=0,gate_deferred=0,budget_blocked=0,switch_alarms=0)
                checkpoints={}
                for j,r in enumerate(seq):
                    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                    nr=Random(base*1000+j)
                    cut=(9,15)[seed%2]
                    v=np.array([7*truth[i]^noise_pattern(nr,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f=(b,truth,hist,obs,hold,v)
                    # Shared 32 independently trusted labels. Small arm uses only
                    # 8 of each independent partition, pays exactly 16 labels.
                    fb=[noise_pattern(nr,regime_at(r,k,32,round(cut*32/24))) for k in range(32)]
                    sig=signature(v)
                    for a in ARMS:
                        res,n,u,nov,sw=infer(f,h,archives.get(a,[]),baseline=a=="adaptive",adaptive=True)
                        st=stats[a]
                        st["direct"]+=n; st["n"]+=len(res)
                        st["forced"]+=sum(y for c,y in res)
                        st["answered"]+=sum(c>=.95 for c,y in res)
                        st["wrong"]+=sum(1-y for c,y in res if c>=.95)
                        st["unknown_alarms"]+=int(u>=TRIGGER)
                        st["switch_alarms"]+=int(sw>=.5)
                        if a not in POLICIES:
                            continue
                        gate,batch=POLICIES[a]
                        past=history[a]
                        recurrent=any(j-t<=WINDOW and np.abs(sig-s).sum()/2<=DISTANCE for t,s in past)
                        if u>=TRIGGER:
                            past.append((j,sig))
                            if gate and not recurrent:
                                st["gate_deferred"]+=1
                                continue
                            if spent[a]+batch>BUDGET:
                                st["budget_blocked"]+=1
                                continue
                            spent[a]+=batch
                            st["calibration"]+=batch
                            st["requests"]+=1
                            k=batch//2
                            st["admitted"]+=int(admission(h,archives[a],fb[:k],fb[16:16+k]))
                    if j+1 in CHECKPOINTS:
                        checkpoints[str(j+1)]={a:dict(**st,total=st["direct"]+st["calibration"]) for a,st in stats.items()}
                assert all(v<=BUDGET for v in spent.values())
                assert all(stats[a]["calibration"]==POLICIES[a][1]*stats[a]["requests"] for a in POLICIES)
                episodes.append(dict(sequence=name,mode=mode,seed=seed,checkpoints=checkpoints))
    def aggregate(es,k,a):
        return {f:sum(e["checkpoints"][str(k)][a][f] for e in es) for f in es[0]["checkpoints"][str(k)][a]}
    def intervals(es,a,b):
        rng=np.random.default_rng(7641)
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
    comparisons=[(a,"expanded") for a in POLICIES]+[("small","original"),("recurrent","original"),("recurrent_small","small"),("recurrent_small","recurrent")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,horizon=HORIZON,provider_calls=0,
                history_labels=len(episodes)*192,
                results={s:{str(k):{a:aggregate(es,k,a) for a in ARMS} for k in CHECKPOINTS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
