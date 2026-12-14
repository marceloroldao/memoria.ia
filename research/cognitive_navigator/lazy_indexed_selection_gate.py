"""M14.10: lazy indexed candidate selection after AC-3."""
from collections import defaultdict
from random import Random
from time import perf_counter_ns
import json
from .generic_domain_propagation_gate import fixture as old_fixture, prune, KINDS, BUDGETS
from .generic_constraint_graph_gate import build_index, resolve, expand, independent, status
from .latest_slot_recovery_gate import core, projection
from .conjunctive_goals_gate import SharedExplorer, groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference, TRANSIT, TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-lazy-indexed-selection-v1"
NEW=("wide_sparse","wide_shifted","wide_dense","wide_asymmetric","wide_reverse","wide_parallel")
SEEDS=(141001,141002,141003)

def fixture(seed,n,w,kind):
    if kind in KINDS:
        return old_fixture(seed,n,w,kind)
    rng=Random(seed*1009+n*97+w*31+NEW.index(kind))
    def token(): return "n"+format(rng.getrandbits(64),"016x")
    roots=[token() for _ in range(n)]
    ds=[[token() for _ in range(w)] for _ in roots]
    rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id=f"p{len(rows):06d}"))
    for root,ends in zip(roots,ds):
        for e in ends:
            h=token();add(root,"connected_to",h);add(h,TERMINAL,e)
    edges=[(i,i+1,"connected_to") for i in range(n-1)]
    if kind=="wide_shifted":
        edges.append((n-1,0,"located_at"))
    if kind=="wide_reverse":
        edges=[(j,i,p) for i,j,p in edges]
    if kind=="wide_parallel":
        edges.append((0,1,"located_at"))
    for k,(i,j,p) in enumerate(edges):
        for q,x in enumerate(ds[i]):
            if kind=="wide_dense": targets=range(w)
            elif kind=="wide_asymmetric": targets=range(w) if q==0 else (q,)
            elif kind=="wide_shifted" and k==len(edges)-1: targets=((q+1)%w,)
            elif kind=="wide_parallel" and k==len(edges)-1: targets=((q+1)%w,)
            else: targets=(q,)
            for t in targets: add(x,p,ds[j][t])
    rng.shuffle(edges)
    return rows,roots,edges

def search(parts,edges,ix,lazy):
    ds=[groups(p) for p in parts];n=len(ds)
    incident=[[] for _ in ds]
    for k,(i,j,p) in enumerate(edges):
        incident[i].append(k);incident[j].append(k)
    order=sorted(range(n),key=lambda v:(len(ds[v]),-len(incident[v]),v))
    rank={v:i for i,v in enumerate(order)}
    m=dict(candidate_checks=0,constraint_probes=0,search_states=0,planning_checks=0,
           index_probes=0,target_visits=0,activated=0,avoided=0)
    # Precompute at most one usable inbound index per sufficiently large domain.
    # No access to labels, oracle, or future facts.
    hints={}
    if lazy:
        for v in order:
            m["planning_checks"]+=1
            if len(ds[v])<4:continue
            for k in incident[v]:
                m["planning_checks"]+=1
                i,j,p=edges[k]
                if j==v and rank[i]<rank[v]:
                    hints[v]=(i,p);break
    assign={};witness={};out={}
    def visit(depth):
        m["search_states"]+=1
        if depth==n:
            key=tuple(assign[v] for v in range(n))
            out[key]=tuple(set(ds[v][key[v]]) for v in range(n))+tuple(set(witness[k]) for k in range(len(edges)))
            return
        v=order[depth]
        candidates=ds[v]
        if lazy:
            m["planning_checks"]+=1
            hint=hints.get(v)
            if hint is not None:
                i,p=hint
                m["index_probes"]+=1
                targets=ix.get((p,assign[i]),{})
                if 2*len(targets)<=len(ds[v]):
                    m["activated"]+=1
                    m["target_visits"]+=len(targets)
                    candidates=[x for x in targets if x in ds[v]]
                    m["avoided"]+=len(ds[v])-len(candidates)
        for value in sorted(candidates):
            m["candidate_checks"]+=1;assign[v]=value;added=[]
            for k in incident[v]:
                i,j,p=edges[k]
                if i not in assign or j not in assign:continue
                m["constraint_probes"]+=1
                ws=ix.get((p,assign[i]),{}).get(assign[j])
                if not ws:break
                witness[k]=ws;added.append(k)
            else:visit(depth+1)
            for k in added:del witness[k]
            del assign[v]
    visit(0)
    return out,m

def work(m):
    return sum(m[k] for k in ("candidate_checks","constraint_probes","search_states","planning_checks","index_probes","target_visits"))

def evaluate(seed,n,w,kind):
    rows,roots,edges=fixture(seed,n,w,kind)
    active=projection(core(rows));adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    ref=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records);expected={key for key,_ in full}
    if kind in ("wide_shifted","wide_parallel"):assert not expected
    if kind in ("wide_sparse","wide_reverse"):assert len(expected)==w
    if kind=="wide_dense":assert len(expected)==w**n
    exs=[SharedExplorer(adj,s) for s in roots]
    m=defaultdict(int,cases=1);prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        filtered,_=prune(parts,edges,ix)
        baseline,prior=resolve(filtered,edges,ix)
        # Alternate measurement order to reduce systematic cache advantage.
        measurements={}
        for mode in ((False,True) if (seed+cap+n+w)%2 else (True,False)):
            start=perf_counter_ns();out,c=search(filtered,edges,ix,mode)
            measurements[mode]=(out,c,perf_counter_ns()-start)
        base,bm,bt=measurements[False];alt,am,at=measurements[True]
        assert base==baseline==alt
        assert all(bm[k]==prior[k] for k in ("candidate_checks","constraint_probes","search_states"))
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(alt)==partial
        assert status(alt,complete) in ("incomplete",status(expected,True))
        bw,aw=work(bm),work(am)
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["static_work"]+=bw;m["lazy_work"]+=aw
        m["static_ns"]+=bt;m["lazy_ns"]+=at
        m["wins"]+=int(aw<bw);m["losses"]+=int(aw>bw);m["ties"]+=int(aw==bw)
        m["unsafe"]+=int(status(alt,complete) not in ("incomplete",status(expected,True)))
        for k,v in am.items():m["lazy_"+k]+=v
        if complete:assert expand(alt)==full
    assert complete and set(alt)==expected and [x.proofs for x in exs]==ref
    m["exact_final"]=1
    return dict(m)

def main():
    by=defaultdict(list)
    for seed in SEEDS:
        for n in (3,4):
            for w in (2,4):
                for kind in KINDS:by[kind].append(evaluate(seed,n,w,kind))
            for w in (4,8):
                for kind in NEW:by[kind].append(evaluate(seed,n,w,kind))
    def summarize(rs):return {k:sum(r[k] for r in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in by.items()}
    summary["legacy"]=summarize([r for k in KINDS for r in by[k]])
    summary["new"]=summarize([r for k in NEW for r in by[k]])
    summary["all"]=summarize([r for v in by.values() for r in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==216 and a["checkpoints"]==a["exact_checkpoints"]==1080 and a["unsafe"]==0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))
if __name__=="__main__":main()
