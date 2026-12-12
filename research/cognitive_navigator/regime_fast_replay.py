"""M8.2: exact replay specialization benchmark."""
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

from .regime_trust import infer_trace, probabilities, TTL
from .regime_cross_family import noise_batch
from .replay_exact import replay_exact

FAMILIES=("original","independent","bursty")
THRESHOLD=.95
ARMS=("expanded","learned","full","lazy","fast_lazy")

def decision(q,p=None):
    conf=np.maximum(q,1-q)
    if p is not None:
        _,_,conf=probabilities(q,p)
    return conf>=THRESHOLD

def conditional_guard(q,archive,inputs,h,trace):
    eligible=decision(q)
    if not archive or not np.any(eligible):
        return eligible,0
    p,n,_,_,witnesses=infer_trace(inputs,h,[],replay=trace)
    assert n==len(trace) and witnesses==trace
    return decision(q,p),1

def fast_guard(q,archive,inputs,h,trace):
    eligible=decision(q)
    if not archive or not np.any(eligible):
        return eligible,0,None
    b,_,_,obs,hold,v=inputs
    result=replay_exact(b,h,obs,hold,v,trace)
    return decision(q,result[0]),1,result


def run(seeds=2):
    episodes=[]
    for fi,family in enumerate(FAMILIES):
        for si,(name,seq) in enumerate(SEQUENCES.items()):
            for mi,mode in enumerate(MODES):
                for seed in range(seeds):
                    base=82000000+fi*1000000+si*100000+mi*1000+seed
                    rng=Random(base)
                    h=np.array([estimate(noise_batch(family,rng,[r]*96)) for r in "AB"])
                    archive=[]; history=deque(maxlen=WINDOW); buffer=[]
                    spent=0; expired=0; partial=0; attempts=0; admitted=0
                    stats={a:dict(n=0,forced=0,answered=0,wrong=0,direct=0,inference_ns=0,replays=0,extra_answers=0,extra_wrong=0,missed_answers=0) for a in ARMS}
                    no_archive=0; no_candidate=0; posterior_parity=0; empty_traces=0
                    for j,r in enumerate(seq):
                        b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                        nr=Random(base*1000+j); cut=(9,15)[seed%2]
                        noise=noise_batch(family,nr,[regime_at(r,k,24,cut) for k in range(24)])
                        v=np.array([7*truth[i]^noise[k] for k,i in enumerate(obs)])
                        f=(b,truth,hist,obs,hold,v); sig=signature(v)
                        inputs=(b,None,hist,obs,hold,v)
                        request=matches(history,j,sig) and spent+2<=BUDGET and len(archive)<3
                        t=process_time_ns()
                        q,n,u,residuals,trace=infer_trace(f,h,archive,probes=(0,1) if request else ())
                        learn_ns=process_time_ns()-t
                        t=process_time_ns()
                        e,en,_,_,_=infer_trace(f,h,[])
                        expanded_ns=process_time_ns()-t
                        t=process_time_ns()
                        p,pn,pu,_,replayed=infer_trace(inputs,h,[],replay=trace)
                        full=decision(q,p)
                        full_ns=process_time_ns()-t
                        assert pn==n and replayed==trace
                        t=process_time_ns()
                        lazy,lr=conditional_guard(q,archive,inputs,h,trace)
                        lazy_ns=process_time_ns()-t
                        t=process_time_ns()
                        fast_lazy,fr,fast_result=fast_guard(q,archive,inputs,h,trace)
                        fast_ns=process_time_ns()-t
                        # Audit skipped paths too, outside the measured policy cost.
                        if fast_result is None:
                            fast_result=replay_exact(b,h,obs,hold,v,trace)
                        fp,fn,fu,fres,ft=fast_result
                        assert np.array_equal(fp,p) and fn==pn and fu==pu and fres==[] and ft==replayed
                        posterior_parity+=1
                        empty_traces+=int(not trace)
                        learned=decision(q)
                        expanded=decision(e)
                        no_archive+=int(not archive)
                        no_candidate+=int(bool(archive) and not np.any(learned))
                        if not archive:
                            assert np.array_equal(q,p) and np.array_equal(q,e) and n==en and lr==fr==0
                        assert np.array_equal(lazy,full)
                        assert np.array_equal(fast_lazy,full) and fr==lr
                        y=truth[hold]; wrong=(q>=.5)!=y
                        for a,mask,correct,cost,ns,replays in (
                            ("expanded",expanded,(e>=.5)==y,en,expanded_ns,0),
                            ("learned",learned,~wrong,n,learn_ns,0),
                            ("full",full,~wrong,n,learn_ns+full_ns,1),
                            ("lazy",lazy,~wrong,n,learn_ns+lazy_ns,lr),
                            ("fast_lazy",fast_lazy,~wrong,n,learn_ns+fast_ns,fr)):
                            st=stats[a]
                            st["n"]+=len(y); st["forced"]+=int(correct.sum())
                            st["answered"]+=int(mask.sum()); st["wrong"]+=int((mask&~correct).sum())
                            st["direct"]+=cost; st["inference_ns"]+=ns; st["replays"]+=replays
                            if a in ("full","lazy","fast_lazy"):
                                st["extra_answers"]+=int((mask&~full).sum())
                                st["extra_wrong"]+=int((mask&~full&wrong).sum())
                                st["missed_answers"]+=int((full&~mask).sum())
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
                    assert stats["lazy"]["replays"]==HORIZON-no_archive-no_candidate
                    assert stats["fast_lazy"]["replays"]==stats["lazy"]["replays"] and posterior_parity==HORIZON
                    episodes.append(dict(family=family,sequence=name,mode=mode,seed=seed,arms=stats,admitted=admitted,reused=spent,no_archive=no_archive,no_candidate=no_candidate,posterior_parity=posterior_parity,empty_traces=empty_traces))
    def aggregate(es,a):
        return {k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]}
    def intervals(es,a,b):
        rng=np.random.default_rng(8221); strata={}
        for i,e in enumerate(es):
            strata.setdefault((e["family"],e["sequence"],e["mode"]),[]).append(i)
        idx=np.concatenate([rng.choice(ids,(2000,len(ids)),replace=True) for ids in strata.values()],axis=1)
        def values(arm):
            z=np.array([[e["arms"][arm][k] for k in ("direct","answered","wrong","n","replays","inference_ns")] for e in es],dtype=float)[idx].sum(axis=1)
            return np.stack((z[:,0]/len(es),z[:,1]/z[:,3],z[:,2]/z[:,3],z[:,2]/np.maximum(z[:,1],1),z[:,4]/(len(es)*HORIZON),z[:,5]/(len(es)*HORIZON)/1e6),axis=1)
        d=values(a)-values(b)
        return {f:[float(x) for x in np.quantile(d[:,i],[.025,.5,.975])] for i,f in enumerate(("labels_per_trajectory","coverage","wrong_per_query","selective_risk","replay_fraction","cpu_ms_per_block"))}
    groups={"all":episodes,**{f:[e for e in episodes if e["family"]==f] for f in FAMILIES}}
    comparisons=[("fast_lazy","lazy"),("fast_lazy","full"),("fast_lazy","learned"),("fast_lazy","expanded")]
    return dict(episodes=len(episodes),blocks=len(episodes)*HORIZON,provider_calls=0,extra_replay_labels=0,
                results={s:{a:aggregate(es,a) for a in ARMS} for s,es in groups.items()},
                by_family_sequence={f:{s:{a:aggregate([e for e in groups[f] if e["sequence"]==s],a) for a in ARMS} for s in SEQUENCES} for f in FAMILIES},
                diagnostics={s:{k:sum(e[k] for e in es) for k in ("admitted","reused","no_archive","no_candidate","posterior_parity","empty_traces")} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
