"""M10.2: evaluate frozen M10.1 policies on authored ambiguous dialogue."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .dialogue_evidence_gate import Lexical,K,GROUPS,SIZES
from .dialogue_anchor_gate import anchored,ARMS,MAX_DF
from .dialogue_ambiguous_fixture import fixture,audit

CONDITIONS=("unique","common","implicit")
SEEDS=(102201,102202)

def run(n,seed):
    texts,tasks=fixture(n,seed)
    with TemporaryDirectory(prefix="mcn-anchor-") as tmp:
        raw=StructuralObservationStore(Path(tmp)/"raw",backend="sqlite",allow_fallback=False)
        ids=[ingest(raw,t,i) for i,t in enumerate(texts)]
        rows=raw.ordered_from(0)
        index=StructuralTrajectoryIndex();index.sync_observations(raw)
        snapshot=index.snapshot()
        tid_by_seq={t.sequence:t.trajectory_id for t in snapshot}
        seq_by_tid={v:k for k,v in tid_by_seq.items()}
        assert len(tid_by_seq)==n
        lex=Lexical(texts)
        stats={a:{g:dict(queries=0,complete=0,retrieved_gold=0,required_gold=0,documents=0,words=0,query_ns=0,init_ns=0,
            operations=0,seed_gold=0,anchor_gold=0,anchor_hits=0,lexical_candidates=0,expanded_candidates=0,lost_bm25_gold=0,new_gold=0) for g in (*GROUPS,*CONDITIONS)} for a in ARMS}
        details=[]
        for qi,task in enumerate(tasks):
            required=set(task["required"]); terms=sorted((w,len(lex.post[w])) for w in set(tokenize(task["query"])) if 0<len(lex.post.get(w,()))<=MAX_DF)
            record={"group":task["group"],"condition":task["condition"],"rare_terms":len(terms),"min_positive_df":min((len(lex.post[w]) for w in set(tokenize(task["query"])) if w in lex.post),default=0),"arms":{}}
            order=ARMS[qi%len(ARMS):]+ARMS[:qi%len(ARMS)]
            for a in order:
                t=perf_counter_ns()
                nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=128,max_rows=64,max_seconds=120)
                init_ns=perf_counter_ns()-t
                t=perf_counter_ns()
                selected,d=anchored(nav,lex,task["query"],a,seq_by_tid)
                assert len(selected)<=K and len(selected)==len(set(selected))
                for j in selected:
                    w=nav.witnesses(tid_by_seq[j])
                    assert w["status"]=="observed" and w["observation_id"]==ids[j] and w["source_text"]==texts[j]
                elapsed=perf_counter_ns()-t
                found=required&set(selected); base=required&set(d["bm25"]); anchor=required&set(d["anchors"])
                values=dict(queries=1,complete=int(found==required),retrieved_gold=len(found),required_gold=len(required),
                    documents=len(selected),words=sum(len(texts[j].split()) for j in selected),query_ns=elapsed,init_ns=init_ns,
                    operations=d["operations"]+len(selected),seed_gold=len(required&set(d["seed4"])),anchor_gold=len(anchor),
                    anchor_hits=int(bool(anchor)),lexical_candidates=d["lexical_candidates"],expanded_candidates=len(d["expanded"]),
                    lost_bm25_gold=len(base-found),new_gold=len(found-base))
                assert len(found)-len(base)==values["new_gold"]-values["lost_bm25_gold"]
                if a.startswith("anchor"):assert set(d["anchors"])<=set(selected)
                for g in (task["group"],task["condition"]):
                    for key,val in values.items():stats[a][g][key]+=val
                record["arms"][a]={k:values[k] for k in ("complete","retrieved_gold","seed_gold","anchor_gold","lost_bm25_gold","new_gold","query_ns","init_ns")}
            details.append(record)
        assert index.snapshot()==snapshot and raw.ordered_from(0)==rows
    return dict(records=n,seed=seed,partition="authored_holdout",queries=len(tasks),stats=stats,cases=details,logical_memory_unchanged=True)


def main():
    fixture_audit=audit()
    results=[run(n,seed) for n in SIZES for seed in SEEDS]
    print(json.dumps(dict(protocol="mcn-dialogue-ambiguous-v1",fixture_audit=fixture_audit,provider_calls=0,results=results),sort_keys=True))
if __name__=="__main__":main()
