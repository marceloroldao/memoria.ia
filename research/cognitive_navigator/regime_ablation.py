"""M7.2 preregistered ablation: separate stopping, hypotheses, and admission."""
import json
from random import Random
import numpy as np
from .active_uncertainty import fixture, MODES, summarize
from .regime_discovery import estimate, admission
from .regime_budget import infer, pattern, regime_at, TRIGGER, CALIBRATION, BUDGET

ARMS=("fixed","adaptive","expanded","sham","learn")
SEQUENCES={"stable":"AAAAAAAAA","change":"ACCACBDDS","reordered":"ABDDACDCS"}
# New disjoint seeds; shared fixtures and acquisition samples across arms.
def run(seeds=8):
    rows={a:[] for a in ARMS}
    episodes=[]
    phase={s:{str(j):{a:dict(novel=0,switch=0,requests=0,admitted=0) for a in ARMS} for j in range(len(seq))} for s,seq in SEQUENCES.items()}
    for si,(name,seq) in enumerate(SEQUENCES.items()):
        for mi,mode in enumerate(MODES):
            for seed in range(seeds):
                base=742900+si*100000+mi*1000+seed
                rng=Random(base)
                h=np.array([estimate([pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archive=[]
                stats={a:dict(direct=0,calibration=0,correct=0,wrong=0,answered=0,forced=0,n=0) for a in ARMS}
                spent=0
                for j,r in enumerate(seq):
                    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                    noise=Random(base*1000+j)
                    cut=(9,15)[seed%2]
                    v=np.array([7*truth[i]^pattern(noise,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f=(b,truth,hist,obs,hold,v)
                    feedback=[pattern(noise,regime_at(r,k,32,round(cut*32/24))) for k in range(32)]
                    predictions={}
                    for a in ARMS:
                        # Sham and expanded have identical predictions; sham pays exactly
                        # the learn arm's calibration costs but cannot retain the model.
                        predictions[a]=infer(f,h,archive if a=="learn" else [],
                                             baseline=a in ("fixed","adaptive"),adaptive=a!="fixed")
                        res,n,u,nov,sw=predictions[a]
                        rows[a].extend(res)
                        st=stats[a]
                        st["direct"]+=n
                        st["n"]+=len(res)
                        st["forced"]+=sum(y for c,y in res)
                        st["correct"]+=sum(y for c,y in res if c>=.95)
                        st["wrong"]+=sum(1-y for c,y in res if c>=.95)
                        st["answered"]+=sum(c>=.95 for c,y in res)
                        p=phase[name][str(j)][a]
                        p["novel"]+=int(nov>=.5)
                        p["switch"]+=int(sw>=.5)
                    assert predictions["expanded"]==predictions["sham"]
                    if predictions["learn"][2]>=TRIGGER and spent+CALIBRATION<=BUDGET:
                        spent+=CALIBRATION
                        for a in ("learn","sham"):
                            stats[a]["calibration"]+=CALIBRATION
                            phase[name][str(j)][a]["requests"]+=1
                        phase[name][str(j)]["learn"]["admitted"]+=int(admission(h,archive,feedback[:16],feedback[16:]))
                assert spent<=BUDGET
                for st in stats.values():
                    st["total"]=st["direct"]+st["calibration"]
                    assert st["correct"]+st["wrong"]==st["answered"]
                episodes.append(dict(sequence=name,mode=mode,seed=seed,arms=stats))
    def aggregate(es,a):
        return {k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]}
    def metrics(s):
        return dict(total=float(s["total"]),error=s["wrong"]/s["n"],
                    coverage=s["answered"]/s["n"],forced=s["forced"]/s["n"])
    def bootstrap(a,b):
        # Resample independent trajectories within each sequence/mode stratum.
        rng=np.random.default_rng(7421)
        strata={}
        for i,e in enumerate(episodes):
            strata.setdefault((e["sequence"],e["mode"]),[]).append(i)
        idx=np.concatenate([rng.choice(ids,(2000,len(ids)),replace=True) for ids in strata.values()],axis=1)
        keys=("total","wrong","n","answered","forced")
        def values(arm):
            z=np.array([[e["arms"][arm][k] for k in keys] for e in episodes],dtype=float)[idx].sum(axis=1)
            return np.stack((z[:,0]/len(episodes),z[:,1]/z[:,2],z[:,3]/z[:,2],z[:,4]/z[:,2]),axis=1)
        delta=values(a)-values(b)
        return {k:[float(x) for x in np.quantile(delta[:,i],[.025,.5,.975])] for i,k in enumerate(("labels_per_trajectory","wrong_per_query","coverage","forced_accuracy"))}
    overall={a:dict(**aggregate(episodes,a),retrospective=summarize(rows[a])) for a in ARMS}
    assert overall["learn"]["calibration"]==overall["sham"]["calibration"]
    assert overall["expanded"]["calibration"]==0
    assert all(overall[a]["n"]==len(episodes)*9*24 for a in ARMS)
    return dict(episodes=len(episodes),blocks=len(episodes)*9,provider_calls=0,
                history_labels=len(episodes)*192,overall=overall,phase=phase,
                by_sequence={s:{a:aggregate([e for e in episodes if e["sequence"]==s],a) for a in ARMS} for s in SEQUENCES},
                paired_intervals={a+"_minus_"+b:bootstrap(a,b) for a,b in (("adaptive","fixed"),("expanded","adaptive"),("learn","sham"),("learn","adaptive"))})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
