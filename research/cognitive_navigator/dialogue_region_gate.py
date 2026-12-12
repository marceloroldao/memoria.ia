"""M10.4: coherent selection directly from the exposed candidate pool."""
import json
from collections import defaultdict
from heapq import heappush, heappop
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

REGIONS=("direct_region","bridge_region","combined_region")
OUTPUTS=(*ARMS,*REGIONS)
MAX_DF=12

def address_postings(snapshot):
    posts=defaultdict(list)
    addresses={}
    for row in snapshot:
        addresses[row.sequence]=frozenset(row.addresses)
        for addr in addresses[row.sequence]:posts[addr].append(row.sequence)
    return addresses,posts

def region(pool,anchors,seeds,scores,addresses,posts,mode):
    # All costs fixed before this diagnostic run. No gold or case labels.
    pool=set(pool)
    roots={i:0 for i in anchors if i in pool}
    for i in seeds:
        if i in pool:roots.setdefault(i,3 if anchors else 0)
    dist=dict(roots); parent={i:None for i in roots}; heap=[]
    for i,cost in sorted(roots.items()):heappush(heap,(cost,i))
    probes=0; settled=set()
    while heap:
        cost,i=heappop(heap)
        if dist[i]!=cost or i in settled:continue
        settled.add(i)
        if mode=="direct_region" and i not in roots:continue
        edges={}
        for addr in sorted(addresses[i]):
            p=posts[addr];df=len(p)
            if not 2<=df<=MAX_DF:continue
            edge=1+int(df>2)+int(df>6)
            for j in p:
                if j!=i and j in pool:
                    key=(edge,0,addr)
                    if j not in edges or key<edges[j]:edges[j]=key
        if mode!="bridge_region":
            for j in (i-2,i-1,i+1,i+2):
                if j in pool:
                    key=(1+abs(j-i),1,0)
                    if j not in edges or key<edges[j]:edges[j]=key
        for j,(edge,kind,addr) in sorted(edges.items()):
            probes+=1
            if kind==0:assert addr in addresses[i] and addr in addresses[j]
            else:assert 1<=abs(j-i)<=2
            if mode=="direct_region" and j in roots:continue
            candidate=cost+edge
            if candidate<dist.get(j,10**9):
                dist[j]=candidate;parent[j]=(i,kind,addr)
                if mode!="direct_region":heappush(heap,(candidate,j))
    # Strictly positive path lengths: a selected non-root has its predecessor
    # earlier in the order. Never claim the edge is semantic entailment.
    ranked=sorted(pool,key=lambda j:(dist.get(j,10**9),-scores.get(j,0),j))
    picked=ranked[:K]; prior=set()
    for j in picked:
        if parent.get(j) is not None:assert parent[j][0] in prior
        prior.add(j)
    return picked,dict(reachable=len(dist),edges_examined=probes,
                       linked_selected=sum(parent.get(j) is not None for j in picked),
                       unreachable_selected=sum(j not in dist for j in picked))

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
        addresses,posts=address_postings(snapshot)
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
            pool=set().union(*(lists[a] for a in ARMS),*(d["expanded"]+d["anchors"] for d in diags.values()))
            anchors=sorted(set().union(*(d["anchors"] for d in diags.values())))
            seeds=diags["bm25"]["seed4"]
            t=perf_counter_ns()
            _,scores=lex.rank(task["query"])
            score_ns=perf_counter_ns()-t
            pool_ns=sum(selection_ns[a] for a in ARMS)+score_ns
            pool_ops=sum(ops[a] for a in ARMS)
            diagnostics={}
            for a in REGIONS:
                t=perf_counter_ns()
                lists[a],diagnostics[a]=region(pool,anchors,seeds,scores,addresses,posts,a)
                selection_ns[a]=pool_ns+perf_counter_ns()-t
                ops[a]=pool_ops
            # Gold is available only for scoring, after every selection.
            required=set(task["required"])
            base=required&set(lists["bm25"])
            case=dict(group=task["group"],condition=task.get("condition"),init_ns=init_ns,
                      pool_size=len(pool),pool_gold=len(required&pool),required_gold=len(required),
                      root_count=len(set(anchors+seeds)),diagnostics=diagnostics,arms={})
            for a in OUTPUTS:
                selected=lists[a]
                assert len(selected)<=K and len(selected)==len(set(selected))
                assert set(selected)<=pool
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
    print(json.dumps(dict(protocol="mcn-dialogue-region-v1",provider_calls=0,results=results),sort_keys=True))
if __name__=="__main__":main()
