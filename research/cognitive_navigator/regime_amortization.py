"""M7.3: long-horizon amortization of learned source regimes."""
import json
from random import Random
import numpy as np
from .active_uncertainty import fixture, MODES
from .regime_discovery import estimate, admission
from .regime_budget import infer, pattern, regime_at, TRIGGER, CALIBRATION, BUDGET

HORIZON=48
CHECKPOINTS=(6,12,24,36,48)
ARMS=("adaptive","expanded","sham","learn")
SEQUENCES={
    "stable":"A"*HORIZON,
    "recurring":"ACCACBDDSACD"*4,
    "churn":"ACCACBDDSAEF"+"GEHFIJGEHKIL"+"JMKLNOMPNQRS"+"TRUVWXYZEFGH",
}
assert all(len(s)==HORIZON for s in SEQUENCES.values())
def noise_pattern(rng,r):
    if r in "ABCD":
        return pattern(rng,r)
    # Synthetic additional distributions: deterministic family parameterized by
    # regime, hidden from the learner. Not necessarily all separable.
    k=ord(r)-ord("E")
    a=.06+.08*(k%7)
    b=.08+.10*((k//3)%6)
    c=.04+.12*((k*3)%7)
    shared=rng.random()<a
    return int(shared^(rng.random()<b))+2*int(rng.random()<c)+4*int(shared^(rng.random()<.08+.04*(k%4)))

def empty():
    return dict(direct=0,calibration=0,forced=0,answered=0,wrong=0,n=0,requests=0,admitted=0)
def run(seeds=4):
    episodes=[]
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=753900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([noise_pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archive=[]; spent=0
                stats={a:empty() for a in ARMS}
                snapshots={}
                for j,r in enumerate(seq):
                    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                    nr=Random(base*1000+j)
                    cut=(9,15)[seed%2]
                    v=np.array([7*truth[i]^noise_pattern(nr,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f=(b,truth,hist,obs,hold,v)
                    feedback=[noise_pattern(nr,regime_at(r,k,32,round(cut*32/24))) for k in range(32)]
                    preds={a:infer(f,h,archive if a=="learn" else [],baseline=a=="adaptive",adaptive=True) for a in ("adaptive","expanded","learn")}
                    preds["sham"]=preds["expanded"]
                    for a,(res,n,u,nov,sw) in preds.items():
                        st=stats[a]; st["direct"]+=n; st["n"]+=len(res)
                        st["forced"]+=sum(y for c,y in res)
                        st["answered"]+=sum(c>=.95 for c,y in res)
                        st["wrong"]+=sum(1-y for c,y in res if c>=.95)
                    if preds["learn"][2]>=TRIGGER and spent+CALIBRATION<=BUDGET:
                        spent+=CALIBRATION
                        for a in ("learn","sham"):
                            stats[a]["calibration"]+=CALIBRATION
                            stats[a]["requests"]+=1
                        stats["learn"]["admitted"]+=int(admission(h,archive,feedback[:16],feedback[16:]))
                    if j+1 in CHECKPOINTS:
                        snapshots[str(j+1)]={a:dict(**st,total=st["direct"]+st["calibration"]) for a,st in stats.items()}
                assert spent<=BUDGET
                assert stats["sham"]["calibration"]==stats["learn"]["calibration"]
                episodes.append(dict(sequence=name,mode=mode,seed=seed,checkpoints=snapshots))
    def aggregate(es,k,a):
        return {f:sum(e["checkpoints"][str(k)][a][f] for e in es) for f in es[0]["checkpoints"][str(k)][a]}
    def intervals(es,k,other):
        rng=np.random.default_rng(7531)
        strata={}
        for i,e in enumerate(es):
            strata.setdefault((e["sequence"],e["mode"]),[]).append(i)
        idx=np.concatenate([rng.choice(ids,(2000,len(ids)),replace=True) for ids in strata.values()],axis=1)
        def values(a):
            z=np.array([[e["checkpoints"][str(k)][a][f] for f in ("total","forced","answered","wrong","n")] for e in es],dtype=float)[idx].sum(axis=1)
            return np.stack((z[:,0]/len(es),z[:,1]/z[:,4],z[:,2]/z[:,4],z[:,3]/z[:,4]),axis=1)
        d=values("learn")-values(other)
        return {f:[float(x) for x in np.quantile(d[:,i],[.025,.5,.975])] for i,f in enumerate(("labels_per_trajectory","forced_accuracy","coverage","wrong_per_query"))}
    groups={"all":episodes,**{s:[e for e in episodes if e["sequence"]==s] for s in SEQUENCES}}
    results={}
    for s,es in groups.items():
        results[s]={str(k):{a:aggregate(es,k,a) for a in ARMS} for k in CHECKPOINTS}
    def first_checkpoint(data,other):
        # Descriptive only: first measured checkpoint with cumulative cost <= comparator
        # at this and every subsequent measured checkpoint, after any calibration.
        return next((k for k in CHECKPOINTS if data[str(k)]["learn"]["calibration"]>0 and all(data[str(t)]["learn"]["total"]<=data[str(t)][other]["total"] for t in CHECKPOINTS if t>=k)),None)
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,horizon=HORIZON,
                provider_calls=0,history_labels=len(episodes)*192,results=results,
                sustained_checkpoint={s:{a:first_checkpoint(data,a) for a in ("adaptive","expanded")} for s,data in results.items()},
                paired_intervals={s:{a:intervals(es,HORIZON,a) for a in ("adaptive","expanded","sham")} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
