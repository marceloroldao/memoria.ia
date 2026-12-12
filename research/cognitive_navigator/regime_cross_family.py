"""M8.0: frozen trust policies under new synthetic observation families."""
import json
from time import process_time_ns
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

from .regime_trust import infer_trace, probabilities, scores, ARMS, TTL

FAMILIES=("original","independent","bursty")
THRESHOLDS=(.90,.95,.99)

def noise_batch(family,rng,regimes):
    if family=="original":
        return [noise_pattern(rng,r) for r in regimes]
    out=[]
    state=False
    for r in regimes:
        k=ord(r)-65
        if family=="independent":
            rates=(.04+.065*(k%9),.03+.055*((k*3+1)%10),.02+.07*((k*5+2)%8))
            out.append(sum((1<<i)*int(rng.random()<p) for i,p in enumerate(rates)))
        else:
            # Correlated errors across observations: two-state Markov burst
            # process with regime-dependent entry/exit rates.
            enter=.025+.045*(k%8)
            leave=.10+.065*((k*3+2)%8)
            state=(rng.random()>=leave) if state else (rng.random()<enter)
            z=7 if state else 0
            for i in range(3):
                if rng.random()<.025+.035*((k+i*3)%6):
                    z^=1<<i
            out.append(z)
    return out

def run(seeds=2):
    episodes=[]
    for fi,family in enumerate(FAMILIES):
        for si,(name,seq) in enumerate(SEQUENCES.items()):
            for mi,mode in enumerate(MODES):
                for seed in range(seeds):
                    base=80000000+fi*1000000+si*100000+mi*1000+seed
                    rng=Random(base)
                    h=np.array([estimate(noise_batch(family,rng,[r]*96)) for r in "AB"])
                    archive=[]; history=deque(maxlen=WINDOW); buffer=[]
                    spent=0; expired=0; partial=0; attempts=0; admitted=0
                    stats={a:dict(n=0,forced=0,answered=0,wrong=0,brier=0.,logloss=0.,direct=0,inference_ns=0) for a in ARMS}
                    rows={a:[] for a in ARMS}
                    disagreements=0
                    for j,r in enumerate(seq):
                        b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                        nr=Random(base*1000+j); cut=(9,15)[seed%2]
                        noise=noise_batch(family,nr,[regime_at(r,k,24,cut) for k in range(24)])
                        v=np.array([7*truth[i]^noise[k] for k,i in enumerate(obs)])
                        f=(b,truth,hist,obs,hold,v); sig=signature(v)
                        request=matches(history,j,sig) and spent+2<=BUDGET and len(archive)<3
                        probes=(0,1) if request else ()
                        t0=process_time_ns()
                        q,n,u,residuals,trace=infer_trace(f,h,archive,probes=probes)
                        learn_ns=process_time_ns()-t0
                        t0=process_time_ns()
                        e,en,_,_,_=infer_trace(f,h,[])
                        expanded_ns=process_time_ns()-t0
                        t0=process_time_ns()
                        p,pn,_,_,replayed=infer_trace((b,None,hist,obs,hold,v),h,[],replay=trace)
                        replay_ns=process_time_ns()-t0
                        assert pn==n and replayed==trace
                        # Replay acquires no labels; it consumes only witnessed (index,value).
                        t0=process_time_ns()
                        guard,agree,gconf=probabilities(q,p)
                        guard_ns=process_time_ns()-t0
                        t0=process_time_ns()
                        blend=(q+p)/2
                        blend_ns=process_time_ns()-t0
                        timings={"expanded":expanded_ns,"learned":learn_ns,"replay":learn_ns+replay_ns,"guard":learn_ns+replay_ns+guard_ns,"blend":learn_ns+replay_ns+blend_ns}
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
                            stats[a]["inference_ns"]+=timings[a]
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
                    episodes.append(dict(family=family,sequence=name,mode=mode,seed=seed,arms=stats,rows=rows,disagreements=disagreements,admitted=admitted,reused=spent))

    # Rank only after inference. The same count per trajectory for every arm.
    for e in episodes:
        ranked={a:sorted((x for x in e["rows"][a] if x[0]>.5),key=lambda x:-x[0]) for a in ARMS}
        limit=min(int(.65*len(e["rows"]["expanded"])),*(len(v) for v in ranked.values()))
        for a in ARMS:
            st=e["arms"][a]
            st["matched65_answered"]=limit
            st["matched65_wrong"]=sum(1-y for _,y in ranked[a][:limit])
            for t in THRESHOLDS:
                key=str(int(t*100))
                data=e["rows"][a]
                st["answered_"+key]=sum(c>=t for c,y in data)
                st["wrong_"+key]=sum(c>=t and not y for c,y in data)
        del e["rows"]
    def aggregate(es,a):
        return {k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]}
    def intervals(es,a,b):
        rng=np.random.default_rng(8201); strata={}
        for i,e in enumerate(es):
            strata.setdefault((e["family"],e["sequence"],e["mode"]),[]).append(i)
        idx=np.concatenate([rng.choice(ids,(2000,len(ids)),replace=True) for ids in strata.values()],axis=1)
        def values(arm):
            z=np.array([[e["arms"][arm][k] for k in ("direct","forced","answered","wrong","brier","logloss","n","matched65_wrong","matched65_answered")] for e in es],dtype=float)[idx].sum(axis=1)
            return np.stack((z[:,0]/len(es),z[:,1]/z[:,6],z[:,2]/z[:,6],z[:,3]/z[:,6],z[:,4]/z[:,6],z[:,5]/z[:,6],z[:,7]/np.maximum(z[:,8],1)),axis=1)
        d=values(a)-values(b)
        return {f:[float(x) for x in np.quantile(d[:,i],[.025,.5,.975])] for i,f in enumerate(("labels_per_trajectory","forced_accuracy","coverage","wrong_per_query","brier","logloss","matched65_risk"))}
    groups={"all":episodes,**{f:[e for e in episodes if e["family"]==f] for f in FAMILIES}}
    comparisons=[("learned","expanded"),("guard","learned"),("guard","expanded"),("blend","expanded"),("replay","learned")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,provider_calls=0,extra_replay_labels=0,common_history_labels=len(episodes)*192,
                results={s:{a:aggregate(es,a) for a in ARMS} for s,es in groups.items()},
                by_family_sequence={f:{s:{a:aggregate([e for e in groups[f] if e["sequence"]==s],a) for a in ARMS} for s in SEQUENCES} for f in FAMILIES},
                diagnostics={s:{k:sum(e[k] for e in es) for k in ("disagreements","admitted","reused")} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
