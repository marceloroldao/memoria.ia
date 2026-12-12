"""M9.2: native BDR archive transfer into independent synthetic sessions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from random import Random
import numpy as np
from .native_checkpoint import StateStore, canonical
from .audit_native_checkpoint import initial, advance
from .active_uncertainty import fixture
from .regime_cross_family import FAMILIES, noise_batch
from .regime_context import SEQUENCES
from .regime_amortization import HORIZON
from .regime_budget import regime_at
from .regime_discovery import estimate
from .regime_trust import infer_trace
from .regime_fast_replay import fast_guard

MODES=("edge","random8","recall","outside24")
TARGETS=("recurring","churn")
ARMS=("empty","matched","matched_equal","unrelated_equal")
SEEDS=4

def run():
    sources={}; episodes=[]; source_admitted=0; source_reused=0; checkpoints=0
    with TemporaryDirectory(prefix="mcn-transfer-") as root:
        for fi,family in enumerate(FAMILIES):
            for mi,mode in enumerate(MODES):
                for seed in range(SEEDS):
                    base=92000000+fi*1000000+mi*1000+seed
                    args=(family,"recurring",mode,base,seed)
                    state=initial(*args[:-1])
                    path=Path(root)/str(base)
                    with StateStore(path) as store:
                        assert store.save(state); checkpoints+=1
                        for _ in range(HORIZON):
                            advance(state,*args)
                            assert store.save(state); checkpoints+=1
                    expected=canonical(state)
                    del state
                    with StateStore(path) as store:
                        recovered=store.load()
                        assert canonical(recovered)==expected
                        assert store.db.last_sequence()==store.db.durable_sequence()==49
                    sources[(family,mode,seed)]=recovered["archive"]
                    source_admitted+=recovered["admitted"]; source_reused+=recovered["spent"]
        for fi,family in enumerate(FAMILIES):
            other=FAMILIES[(fi+1)%len(FAMILIES)]
            for mi,mode in enumerate(MODES):
                for seed in range(SEEDS):
                    matched=sources[(family,mode,seed)]
                    unrelated=sources[(other,mode,seed)]
                    k=min(len(matched),len(unrelated))
                    archives={"empty":[],"matched":matched,"matched_equal":matched[:k],"unrelated_equal":unrelated[:k]}
                    archives={a:[np.array(x,dtype=float) for x in xs] for a,xs in archives.items()}
                    for si,sequence in enumerate(TARGETS):
                        base=93000000+fi*1000000+mi*1000+seed*10+si
                        rng=Random(base)
                        h=np.array([estimate(noise_batch(family,rng,[r]*96)) for r in "AB"])
                        stats={a:dict(n=0,direct=0,forced=0,answered=0,wrong=0,raw_answered=0,raw_wrong=0,brier=0.,replays=0) for a in ARMS}
                        for j,r in enumerate(SEQUENCES[sequence]):
                            b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                            nr=Random(base*1000+j); cut=(9,15)[seed%2]
                            noise=noise_batch(family,nr,[regime_at(r,i,24,cut) for i in range(24)])
                            v=np.array([7*truth[i]^noise[t] for t,i in enumerate(obs)])
                            f=(b,truth,hist,obs,hold,v)
                            outputs={}
                            for a in ARMS:
                                q,n,u,residuals,trace=infer_trace(f,h,archives[a])
                                assert not residuals
                                mask,replays,_=fast_guard(q,archives[a],(b,None,hist,obs,hold,v),h,trace)
                                outputs[a]=(q,n,mask,trace)
                                y=truth[hold]; correct=(q>=.5)==y
                                raw=np.maximum(q,1-q)>=.95
                                st=stats[a]
                                st["n"]+=len(y); st["direct"]+=n; st["forced"]+=int(correct.sum())
                                st["answered"]+=int(mask.sum()); st["wrong"]+=int((mask&~correct).sum())
                                st["raw_answered"]+=int(raw.sum()); st["raw_wrong"]+=int((raw&~correct).sum())
                                st["brier"]+=float(np.sum((q-y)**2)); st["replays"]+=replays
                            for a in ARMS:
                                if not archives[a]:
                                    q,n,mask,trace=outputs[a]; p,pn,pm,pt=outputs["empty"]
                                    assert np.array_equal(q,p) and n==pn and np.array_equal(mask,pm) and trace==pt
                        episodes.append(dict(family=family,mode=mode,seed=seed,sequence=sequence,
                            matched_size=len(matched),unrelated_size=len(unrelated),equal_size=k,arms=stats))
    def aggregate(es,a):
        return {k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]} if es else {}
    def intervals(es,a,b):
        if not es:return {}
        # Resample seed clusters within mode, preserving linked source families
        # and target sequences; unrelated donors are cyclically coupled.
        rng=np.random.default_rng(9201)
        strata={}
        for i,e in enumerate(es):
            strata.setdefault(e["mode"],{}).setdefault(e["seed"],[]).append(i)
        metrics=[]
        for _ in range(2000):
            ids=[]
            for clusters in strata.values():
                keys=list(clusters)
                for key in rng.choice(keys,len(keys),replace=True): ids.extend(clusters[key])
            def vals(arm):
                t={k:sum(es[i]["arms"][arm][k] for i in ids) for k in ("direct","forced","answered","wrong","n","brier")}
                return np.array([t["direct"]/len(ids),t["forced"]/t["n"],t["answered"]/t["n"],t["wrong"]/t["n"],t["wrong"]/max(t["answered"],1),t["brier"]/t["n"]])
            metrics.append(vals(a)-vals(b))
        return {k:[float(x) for x in np.quantile(np.array(metrics)[:,i],[.025,.5,.975])] for i,k in enumerate(("checks_per_trajectory","forced_accuracy","coverage","wrong_per_query","selective_risk","brier"))}
    groups={"all":episodes,**{f:[e for e in episodes if e["family"]==f] for f in FAMILIES},
            **{s:[e for e in episodes if e["sequence"]==s] for s in TARGETS},
            "matched_nonempty":[e for e in episodes if e["matched_size"]>0],
            "both_nonempty":[e for e in episodes if e["equal_size"]>0]}
    comparisons=[("matched","empty"),("matched_equal","unrelated_equal"),("matched_equal","empty"),("unrelated_equal","empty")]
    return dict(source_sessions=len(sources),source_checkpoints=checkpoints,source_admitted=source_admitted,source_reused=source_reused,
                source_nonempty=sum(bool(a) for a in sources.values()),target_sessions=len(episodes),blocks=len(episodes)*HORIZON,
                target_history_labels=len(episodes)*192,source_history_labels=len(sources)*192,provider_calls=0,target_admissions=0,
                group_sizes={s:len(es) for s,es in groups.items()},
                results={s:{a:aggregate(es,a) for a in ARMS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
