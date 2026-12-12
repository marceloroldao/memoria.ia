"""M10.3: portfolio complementarity and fixed-budget rank fusion (development only)."""
import json
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .dialogue_evidence_gate import fixture,Lexical,K,SIZES,SEEDS
from .dialogue_anchor_gate import anchored,ARMS,FRESH
from .dialogue_ambiguous_fixture import fixture as authored,audit

# One vote for each distinct retrieval approach, not all correlated variants.
PORTFOLIO=("bm25","old_combined","anchor_temporal","anchor_bridge")
FUSIONS=("fusion","fusion_reserve")
OUTPUTS=(*ARMS,*FUSIONS)

def fuse(lists,reserve=0):
    score=defaultdict(Fraction)
    for a in PORTFOLIO:
        for rank,j in enumerate(lists[a],1):
            score[j]+=Fraction(1,K+rank)
    ranked=sorted(score,key=lambda j:(-score[j],j))
    return list(dict.fromkeys(lists["bm25"][:reserve]+ranked))[:K]

def run(n,seed,corpus):
    texts,tasks=(authored if corpus=="authored" else fixture)(n,seed)
    with TemporaryDirectory(prefix="mcn-portfolio-") as tmp:
        raw=StructuralObservationStore(Path(tmp)/"raw",backend="sqlite",allow_fallback=False)
        ids=[ingest(raw,t,i) for i,t in enumerate(texts)]
        rows=raw.ordered_from(0)
        index=StructuralTrajectoryIndex();index.sync_observations(raw)
        snapshot=index.snapshot()
        tid_by_seq={t.sequence:t.trajectory_id for t in snapshot}
        seq_by_tid={v:k for k,v in tid_by_seq.items()}
        assert len(tid_by_seq)==n
        lex=Lexical(texts)
        cases=[]
        for qi,task in enumerate(tasks):
            t=perf_counter_ns()
            nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_rows=64,max_seconds=120)
            init_ns=perf_counter_ns()-t
            lists={}; diags={}; selection_ns={}; ops={}
            order=ARMS[qi%len(ARMS):]+ARMS[:qi%len(ARMS)]
            for a in order:
                t=perf_counter_ns()
                lists[a],diags[a]=anchored(nav,lex,task["query"],a,seq_by_tid)
                selection_ns[a]=perf_counter_ns()-t
                ops[a]=diags[a]["operations"]
            for a,reserve in zip(FUSIONS,(0,4)):
                t=perf_counter_ns()
                lists[a]=fuse(lists,reserve)
                selection_ns[a]=perf_counter_ns()-t+sum(selection_ns[p] for p in PORTFOLIO)
                ops[a]=sum(ops[p] for p in PORTFOLIO)
            # Gold never enters selection. The following ceilings are scoring-only.
            required=set(task["required"])
            base=required&set(lists["bm25"])
            union=set().union(*(lists[a] for a in PORTFOLIO))
            all_union=set().union(*(lists[a] for a in ARMS))
            visible_pool=all_union.union(*(d["expanded"]+d["anchors"] for d in diags.values()))
            best_single=max(len(required&set(lists[a])) for a in PORTFOLIO)
            assert union<=all_union<=visible_pool
            case=dict(group=task["group"],condition=task.get("condition"),init_ns=init_ns,
                      union_size=len(union),union_gold=len(required&union),all_union_gold=len(required&all_union),
                      visible_pool_gold=len(required&visible_pool),best_single_gold=best_single,
                      required_gold=len(required),arms={})
            for a in OUTPUTS:
                selected=lists[a]
                assert len(selected)<=K and len(selected)==len(set(selected))
                if a in FUSIONS:assert set(selected)<=union
                if a=="fusion_reserve":assert selected[:4]==lists["bm25"][:4]
                t=perf_counter_ns()
                for j in selected:
                    w=nav.witnesses(tid_by_seq[j])
                    assert w["status"]=="observed" and w["observation_id"]==ids[j] and w["source_text"]==texts[j]
                witness_ns=perf_counter_ns()-t
                found=required&set(selected)
                case["arms"][a]=dict(complete=int(found==required),retrieved_gold=len(found),
                  lost_bm25_gold=len(base-found),new_gold=len(found-base),documents=len(selected),
                  words=sum(len(texts[j].split()) for j in selected),selection_ns=selection_ns[a],
                  witness_ns=witness_ns,operations=ops[a]+len(selected))
                assert len(found)-len(base)==len(found-base)-len(base-found)
            cases.append(case)
        assert index.snapshot()==snapshot and raw.ordered_from(0)==rows
    return dict(records=n,seed=seed,corpus=corpus,queries=len(tasks),cases=cases,logical_memory_unchanged=True)

def main():
    assert audit()["fixture_audit"]
    results=[run(n,s,"synthetic") for n in SIZES for s in (*SEEDS,*FRESH)]
    results.extend(run(n,s,"authored") for n in SIZES for s in (102201,102202))
    print(json.dumps(dict(protocol="mcn-dialogue-portfolio-v1",provider_calls=0,results=results),sort_keys=True))
if __name__=="__main__":main()
