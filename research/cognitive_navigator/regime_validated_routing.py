"""M9.4: chronological challenge before activation of persisted source models."""
import json
from time import process_time_ns
from pathlib import Path
from tempfile import TemporaryDirectory
from random import Random
import numpy as np
from .native_checkpoint import StateStore, canonical, digest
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
ARMS=("empty","autonomous","validated","family_restricted")
WINDOW=4
MIN_WITNESSES=8
MARGIN=.15
SEEDS=4

def library(sources):
    # Content-addressed candidates, provenance separate from selection scores.
    by_id={}
    for (family,mode,seed),models in sorted(sources.items()):
        for model in models:
            ident=digest(canonical(model))
            entry=by_id.setdefault(ident,dict(id=ident,p=model,origins=[]))
            entry["origins"].append([family,mode,seed])
    return [by_id[k] for k in sorted(by_id)]

def route(h,candidates,past):
    # No regime/family label, latent truth, or heldout output available here.
    values=[e for batch in past for e in batch]
    if len(values)<MIN_WITNESSES or not candidates:
        return None
    def loss(p):
        return float(-np.log(np.asarray(p)[values]).mean())
    reference=min(loss(p) for p in [*h,np.full(8,.125)])
    scored=sorted((loss(c["p"]),c["id"]) for c in candidates)
    best,ident=scored[0]
    return ident if reference-best>=MARGIN else None

def route_validated(h,candidates,past):
    # Exactly four prior blocks: fit on the older two, challenge on the newer two.
    # Choose one candidate on fit, then either accept it or reject it; no reranking
    # on challenge. Both partitions must improve against the best reference.
    if len(past)!=4 or not candidates:
        return None
    fit=[e for batch in past[:2] for e in batch]
    challenge=[e for batch in past[2:] for e in batch]
    if min(len(fit),len(challenge))<4:
        return None
    def loss(p,values):
        return float(-np.log(np.asarray(p)[values]).mean())
    reference=[*h,np.full(8,.125)]
    best=min(candidates,key=lambda c:(loss(c["p"],fit),c["id"]))
    if min(loss(p,fit) for p in reference)-loss(best["p"],fit)<MARGIN:
        return None
    if min(loss(p,challenge) for p in reference)-loss(best["p"],challenge)<MARGIN:
        return None
    return best["id"]

def run():
    sources={}; episodes=[]; source_admitted=0; source_reused=0; checkpoints=0
    with TemporaryDirectory(prefix="mcn-transfer-") as root:
        for fi,family in enumerate(FAMILIES):
            for mi,mode in enumerate(MODES):
                for seed in range(SEEDS):
                    base=96000000+fi*1000000+mi*1000+seed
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
        entries=library(sources)
        by_id={c["id"]:c for c in entries}
        assert len(by_id)==len(entries) and entries
        # Persist the deduplicated library in its own isolated native root.
        from .native_checkpoint import FORMAT
        payload=dict(format=FORMAT,run_id="mcn-library-v2",cursor=0,entries=entries)
        with StateStore(Path(root)/"library") as store:
            assert store.save(payload)
        with StateStore(Path(root)/"library") as store:
            recovered=store.load()
            assert canonical(recovered)==canonical(payload)
        entries=recovered["entries"]
        by_id={c["id"]:c for c in entries}
        public=[dict(id=c["id"],p=c["p"]) for c in entries]
        for fi,family in enumerate(FAMILIES):
            restricted=[dict(id=c["id"],p=c["p"]) for c in entries if any(o[0]==family for o in c["origins"])]
            for mi,mode in enumerate(MODES):
                for seed in range(SEEDS):
                    for si,sequence in enumerate(TARGETS):
                        base=97000000+fi*1000000+mi*1000+seed*10+si
                        rng=Random(base)
                        h=np.array([estimate(noise_batch(family,rng,[r]*96)) for r in "AB"])
                        past={a:[] for a in ARMS}
                        stats={a:dict(n=0,direct=0,forced=0,answered=0,wrong=0,raw_answered=0,raw_wrong=0,brier=0.,replays=0,active=0,cross_family=0,witnesses=0,switches=0,cpu_ns=0) for a in ARMS}
                        previous=dict.fromkeys(ARMS,None)
                        for j,r in enumerate(SEQUENCES[sequence]):
                            # Select BEFORE generating or examining the current block.
                            ids={}; route_ns={}
                            for a in ARMS:
                                t=process_time_ns()
                                ids[a]=None if a=="empty" else (
                                    route_validated(h,public,past[a]) if a=="validated" else
                                    route(h,restricted if a=="family_restricted" else public,past[a]))
                                route_ns[a]=process_time_ns()-t
                            b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                            nr=Random(base*1000+j); cut=(9,15)[seed%2]
                            noise=noise_batch(family,nr,[regime_at(r,t,24,cut) for t in range(24)])
                            v=np.array([7*truth[i]^noise[t] for t,i in enumerate(obs)])
                            f=(b,truth,hist,obs,hold,v)
                            for a in ARMS:
                                t=process_time_ns()
                                ident=ids[a]
                                archive=[] if ident is None else [np.array(by_id[ident]["p"],dtype=float)]
                                q,n,u,residuals,trace=infer_trace(f,h,archive)
                                assert not residuals and n==len(trace)<=8
                                mask,replays,_=fast_guard(q,archive,(b,None,hist,obs,hold,v),h,trace)
                                cpu=process_time_ns()-t+route_ns[a]
                                y=truth[hold]; correct=(q>=.5)==y
                                raw=np.maximum(q,1-q)>=.95
                                st=stats[a]
                                st["cpu_ns"]+=cpu
                                st["n"]+=len(y); st["direct"]+=n; st["forced"]+=int(correct.sum())
                                st["answered"]+=int(mask.sum()); st["wrong"]+=int((mask&~correct).sum())
                                st["raw_answered"]+=int(raw.sum()); st["raw_wrong"]+=int((raw&~correct).sum())
                                st["brier"]+=float(np.sum((q-y)**2)); st["replays"]+=replays
                                st["active"]+=int(ident is not None)
                                st["cross_family"]+=int(ident is not None and not any(o[0]==family for o in by_id[ident]["origins"]))
                                st["switches"]+=int(ident!=previous[a]); previous[a]=ident
                                # Exact residuals from already purchased verification only.
                                pos={int(i):t for t,i in enumerate(obs)}
                                batch=[int(v[pos[i]])^(7*int(value)) for i,value in trace]
                                assert len(batch)==n and all(0<=e<8 for e in batch)
                                st["witnesses"]+=len(batch)
                                past[a].append(batch)
                                past[a]=past[a][-WINDOW:]
                        assert stats["family_restricted"]["cross_family"]==0
                        assert all(st["witnesses"]==st["direct"] for st in stats.values())
                        episodes.append(dict(family=family,mode=mode,seed=seed,sequence=sequence,arms=stats))
    def aggregate(es,a):
        return {k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]} if es else {}
    def intervals(es,a,b):
        if not es:return {}
        # Conditional on the fixed donor library; cluster target seeds within mode.
        rng=np.random.default_rng(9701)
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
            **{s:[e for e in episodes if e["sequence"]==s] for s in TARGETS}}
    comparisons=[("autonomous","empty"),("validated","empty"),("validated","autonomous"),("family_restricted","empty")]
    return dict(source_sessions=len(sources),source_checkpoints=checkpoints,source_admitted=source_admitted,source_reused=source_reused,
                library_candidates=len(entries),library_checkpoints=1,target_sessions=len(episodes),blocks=len(episodes)*HORIZON,
                source_history_labels=len(sources)*192,target_history_labels=len(episodes)*192,
                provider_calls=0,target_admissions=0,extra_selection_labels=0,
                results={s:{a:aggregate(es,a) for a in ARMS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
