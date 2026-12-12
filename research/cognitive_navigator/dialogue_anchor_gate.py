"""M10.1: rare-query anchor and bounded structural/temporal expansion."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .dialogue_evidence_gate import fixture,Lexical,select,K,SIZES,SEEDS,GROUPS

ARMS=("bm25","old_combined","anchor","anchor_temporal","anchor_bridge","anchor_combined")
FRESH=(101101,101102,101103)
ANCHOR_CAP=4
LEXICAL_RESERVE=4
MAX_DF=12
HOPS=2
FRONTIER_CAP=4

def unique(xs):
    return list(dict.fromkeys(xs))

def anchored(nav,lex,query,arm,seq_by_tid):
    ranked,scores=lex.rank(query)
    diag=dict(lexical_candidates=len(ranked),anchors=[],expanded=[],operations=0,seed4=ranked[:4],bm25=ranked[:K])
    if arm=="bm25":return ranked[:K],diag
    if arm=="old_combined":
        ids,ops=select(nav,lex,query,"combined",{},seq_by_tid)
        diag["operations"]=ops
        return ids,diag
    def lookup(w):
        out=nav.refine_text(w);diag["operations"]+=1
        assert out["status"] in ("candidates","unresolved")
        found=[seq_by_tid[m["trajectory_id"]] for m in out["matches"]]
        assert set(found)==set(lex.post[w])
        return found
    # Choose exact rare addresses in the question/context, not in the gold.
    terms=sorted((w for w in set(tokenize(query)) if 0<len(lex.post.get(w,()))<=MAX_DF),
                 key=lambda w:(len(lex.post[w]),w))[:ANCHOR_CAP]
    candidates={}
    for w in terms:
        for i in lookup(w):
            candidates[i]=min(candidates.get(i,MAX_DF+1),len(lex.post[w]))
    anchors=sorted(candidates,key=lambda i:(candidates[i],-scores.get(i,0),i))[:ANCHOR_CAP]
    diag["anchors"]=anchors
    # No rare address: fall back to unchanged lexical retrieval.
    if not anchors:return ranked[:K],diag
    result=unique(anchors+ranked[:LEXICAL_RESERVE])
    bridge=[]; temporal=[]
    if arm in ("anchor_bridge","anchor_combined"):
        visited=set(anchors); used=set(); frontier=anchors
        for _ in range(HOPS):
            reached={}
            for i in frontier:
                rare=sorted((w for w in lex.docs[i] if 2<=len(lex.post[w])<=MAX_DF),
                            key=lambda w:(len(lex.post[w]),w))[:4]
                for w in rare:
                    if w in used:continue
                    used.add(w)
                    for j in lookup(w):
                        if j not in visited:
                            reached[j]=min(reached.get(j,MAX_DF+1),len(lex.post[w]))
            layer=sorted(reached,key=lambda j:(reached[j],-scores.get(j,0),j))
            bridge.extend(layer)
            visited.update(layer)
            frontier=layer[:FRONTIER_CAP]
            if not frontier:break
    if arm in ("anchor_temporal","anchor_combined"):
        temporal=sorted({j for i in anchors for j in range(max(0,i-2),min(lex.n,i+3)) if j not in anchors},
                        key=lambda j:(min(abs(j-i) for i in anchors),-scores.get(j,0),j))
    diag["expanded"]=unique(bridge+temporal)
    streams=[v for v in (bridge,temporal) if v]
    for k in range(max(map(len,streams),default=0)):
        for stream in streams:
            if k<len(stream) and stream[k] not in result and len(result)<K:result.append(stream[k])
    return unique(result+ranked)[:K],diag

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
            operations=0,seed_gold=0,anchor_gold=0,anchor_hits=0,lexical_candidates=0,expanded_candidates=0,lost_bm25_gold=0,new_gold=0) for g in GROUPS} for a in ARMS}
        details=[]
        for qi,task in enumerate(tasks):
            required=set(task["required"]); record={"group":task["group"],"arms":{}}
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
                s=stats[a][task["group"]]
                for key,val in values.items():s[key]+=val
                record["arms"][a]={k:values[k] for k in ("complete","retrieved_gold","seed_gold","anchor_gold","lost_bm25_gold","new_gold","query_ns","init_ns")}
            details.append(record)
        assert index.snapshot()==snapshot and raw.ordered_from(0)==rows
    return dict(records=n,seed=seed,partition="regression" if seed in SEEDS else "fresh",queries=len(tasks),stats=stats,cases=details,logical_memory_unchanged=True)

def main():
    results=[run(n,seed) for n in SIZES for seed in (*SEEDS,*FRESH)]
    print(json.dumps(dict(protocol="mcn-dialogue-anchor-v1",provider_calls=0,results=results),sort_keys=True))
if __name__=="__main__":main()
