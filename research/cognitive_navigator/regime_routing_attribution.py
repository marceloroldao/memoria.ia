"""M9.5: paired same-witness attribution of library effects."""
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
from .replay_exact import replay_exact
from .regime_validated_routing import library, route, route_validated

MODES=("edge","random8","recall","outside24")
TARGETS=("recurring","churn")
POLICIES=("empty","autonomous","validated")
ARMS=("empty","autonomous","validated","auto_replay","validated_replay","auto_on_empty","validated_on_empty")
WINDOW=4
MIN_WITNESSES=8
MARGIN=.15
SEEDS=4

def run():
    sources={}; episodes=[]; source_admitted=0; source_reused=0; checkpoints=0
    with TemporaryDirectory(prefix="mcn-transfer-") as root:
        for fi,family in enumerate(FAMILIES):
            for mi,mode in enumerate(MODES):
                for seed in range(SEEDS):
                    base=98000000+fi*1000000+mi*1000+seed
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
        payload=dict(format=FORMAT,run_id="mcn-library-v3",cursor=0,entries=entries)
        with StateStore(Path(root)/"library") as store:
            assert store.save(payload)
        with StateStore(Path(root)/"library") as store:
            recovered=store.load()
            assert canonical(recovered)==canonical(payload)
        entries=recovered["entries"]
        by_id={c["id"]:c for c in entries}
        public=[dict(id=c["id"],p=c["p"]) for c in entries]
        for fi,family in enumerate(FAMILIES):
            for mi,mode in enumerate(MODES):
                for seed in range(SEEDS):
                    for si,sequence in enumerate(TARGETS):
                        base=99000000+fi*1000000+mi*1000+seed*10+si
                        rng=Random(base)
                        h=np.array([estimate(noise_batch(family,rng,[r]*96)) for r in "AB"])
                        past={a:[] for a in POLICIES}
                        stats={a:dict(n=0,direct=0,forced=0,answered=0,wrong=0,brier=0.,active=0,cpu_ns=0) for a in ARMS}
                        for j,r in enumerate(SEQUENCES[sequence]):
                            ids={"empty":None,"autonomous":route(h,public,past["autonomous"]),
                                 "validated":route_validated(h,public,past["validated"])}
                            b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
                            nr=Random(base*1000+j); cut=(9,15)[seed%2]
                            noise=noise_batch(family,nr,[regime_at(r,t,24,cut) for t in range(24)])
                            v=np.array([7*truth[i]^noise[t] for t,i in enumerate(obs)])
                            f=(b,truth,hist,obs,hold,v)
                            inputs=(b,None,hist,obs,hold,v)
                            out={}
                            y=truth[hold]
                            def record(a,q,n,mask,active,ns):
                                st=stats[a]; correct=(q>=.5)==y
                                st["n"]+=len(y); st["direct"]+=n; st["forced"]+=int(correct.sum())
                                st["answered"]+=int(mask.sum()); st["wrong"]+=int((mask&~correct).sum())
                                st["brier"]+=float(np.sum((q-y)**2)); st["active"]+=int(active)
                                st["cpu_ns"]+=ns
                            for a in POLICIES:
                                ident=ids[a]
                                archive=[] if ident is None else [np.array(by_id[ident]["p"],dtype=float)]
                                t=process_time_ns()
                                q,n,u,residuals,trace=infer_trace(f,h,archive)
                                assert not residuals and n==len(trace)<=8
                                mask,_,_=fast_guard(q,archive,inputs,h,trace)
                                ns=process_time_ns()-t
                                record(a,q,n,mask,bool(archive),ns)
                                out[a]=(q,n,trace,archive)
                                pos={int(i):t for t,i in enumerate(obs)}
                                batch=[int(v[pos[i]])^(7*int(value)) for i,value in trace]
                                assert len(batch)==n
                                past[a].append(batch); past[a]=past[a][-WINDOW:]
                            eq,en,et,_=out["empty"]
                            for a,replay_arm,on_empty_arm in (("autonomous","auto_replay","auto_on_empty"),("validated","validated_replay","validated_on_empty")):
                                q,n,trace,archive=out[a]
                                t=process_time_ns()
                                p,pn,_,_,pt=replay_exact(b,h,obs,hold,v,trace)
                                assert pn==n and pt==trace
                                record(replay_arm,p,n,np.maximum(p,1-p)>=.95,False,process_time_ns()-t)
                                t=process_time_ns()
                                z,zn,_,_,zt=infer_trace(inputs,h,archive,replay=et)
                                assert zn==en and zt==et
                                zm,_,_=fast_guard(z,archive,inputs,h,et)
                                record(on_empty_arm,z,en,zm,bool(archive),process_time_ns()-t)
                                if not archive:
                                    assert np.array_equal(q,eq) and n==en and trace==et
                                    assert np.array_equal(p,q) and np.array_equal(z,eq)
                        assert stats["autonomous"]["direct"]==stats["auto_replay"]["direct"]
                        assert stats["validated"]["direct"]==stats["validated_replay"]["direct"]
                        assert stats["empty"]["direct"]==stats["auto_on_empty"]["direct"]==stats["validated_on_empty"]["direct"]
                        episodes.append(dict(family=family,mode=mode,seed=seed,sequence=sequence,arms=stats))
    def aggregate(es,a):
        return {k:sum(e["arms"][a][k] for e in es) for k in es[0]["arms"][a]} if es else {}
    def intervals(es,a,b):
        if not es:return {}
        # Conditional on the fixed donor library; cluster target seeds within mode.
        rng=np.random.default_rng(9901)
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
    comparisons=[("autonomous","empty"),("validated","empty"),("autonomous","auto_replay"),("validated","validated_replay"),("auto_replay","empty"),("validated_replay","empty"),("auto_on_empty","empty"),("validated_on_empty","empty")]
    return dict(source_sessions=len(sources),source_checkpoints=checkpoints,source_admitted=source_admitted,source_reused=source_reused,
                library_candidates=len(entries),library_checkpoints=1,target_sessions=len(episodes),blocks=len(episodes)*HORIZON,
                source_history_labels=len(sources)*192,target_history_labels=len(episodes)*192,
                provider_calls=0,target_admissions=0,extra_replay_labels=0,
                results={s:{a:aggregate(es,a) for a in ARMS} for s,es in groups.items()},
                paired_intervals={s:{a+"_minus_"+b:intervals(es,a,b) for a,b in comparisons} for s,es in groups.items()})
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
