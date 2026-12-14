"""M14.14: local support selection, frozen rule before held-out execution."""
from collections import defaultdict
from time import perf_counter_ns
from hashlib import sha256
from pathlib import Path
import json
from .conservative_abstention_gate import prune_metadata
from .reused_ac3_support_gate import reuse_search,PROP_KEYS
from .lazy_indexed_selection_gate import search,work,BUDGETS,fixture as wide_fixture
from .heldout_heterogeneous_graphs_gate import fixture as random_fixture,KINDS,PROFILES,SIZES
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import build_index,expand,independent,status
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-local-support-selection-v1"
DEV_SEEDS=(141001,141002)
HOLDOUT_SEEDS=(141401,141409,141419)
WIDE_KINDS=("wide_sparse","wide_asymmetric","wide_dense","wide_shifted","wide_reverse","wide_parallel")

def local_search(parts,edges,ix,arcs,counts):
    ds=[groups(p) for p in parts];n=len(ds)
    incident=[[] for _ in ds]
    for k,(i,j,p) in enumerate(edges):
        incident[i].append(k);incident[j].append(k)
    order=sorted(range(n),key=lambda v:(len(ds[v]),-len(incident[v]),v))
    rank={v:i for i,v in enumerate(order)}
    m=dict(candidate_checks=0,constraint_probes=0,search_states=0,
           planning_checks=2*len(edges),index_probes=0,target_visits=0,activated=0,avoided=0,hints=0)
    hints={}
    # Frozen local rule: surviving target >=3, and conservative pre-AC3
    # support density <= 1/2, only if other endpoint precedes it.
    # No global minimum domain; no oracle, label, or timing.
    for v in order:
        m["planning_checks"]+=1
        if len(ds[v])<3:continue
        best=None
        for k in incident[v]:
            m["planning_checks"]+=1
            i,j,p=edges[k];u=j if i==v else i
            if rank[u]>=rank[v] or not ds[u]:continue
            if 2*counts[k]>len(ds[u])*len(ds[v]):continue
            if best is None or counts[k]*len(ds[best[1]])<best[0]*len(ds[u]):
                best=(counts[k],u,arcs[2*k+int(u==j)][2])
        if best is not None:hints[v]=(best[1],best[2])
    m["hints"]=len(hints)
    # No selected variable: reuse existing static implementation.
    # Charge decision even for fallback, including its duplicate setup.
    if not hints:
        out,c=search(parts,edges,ix,False)
        for k,v in c.items():m[k]=m.get(k,0)+v
        m["planning_checks"]+=n+2*len(edges)+sum(len(p) for p in parts)
        return out,m
    assign={};witness={};out={}
    # Bind the plan once per variable; no global decisions in recursive search.
    providers={}
    for v in order:
        m["planning_checks"]+=1
        if v in hints:
            u,support=hints[v]
            def candidates(v=v,u=u,support=support):
                m["index_probes"]+=1
                targets=support.get(assign[u],())
                m["target_visits"]+=len(targets)
                vals=[x for x in targets if x in ds[v]]
                m["activated"]+=1;m["avoided"]+=len(ds[v])-len(vals)
                return sorted(vals)
            providers[v]=candidates
        else:
            providers[v]=lambda v=v:sorted(ds[v])
    def visit(depth):
        m["search_states"]+=1
        if depth==n:
            key=tuple(assign[v] for v in range(n))
            out[key]=tuple(set(ds[v][key[v]]) for v in range(n))+tuple(set(witness[k]) for k in range(len(edges)))
            return
        v=order[depth]
        for value in providers[v]():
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

def evaluate(rows,roots,edges,seed):
    n=len(roots);active=projection(core(rows));adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    ref=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records);expected={key for key,_ in full}
    exs=[SharedExplorer(adj,s) for s in roots]
    m=defaultdict(int,cases=1,final_bindings=len(expected));prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        measurements={}
        modes=("static","reuse","local");shift=(seed+cap+n)%3
        for mode in modes[shift:]+modes[:shift]:
            start=perf_counter_ns()
            if mode=="static":
                filtered,pm=prune(parts,edges,ix);out,c=search(filtered,edges,ix,False)
            else:
                filtered,pm,arcs,counts,_=prune_metadata(parts,edges,ix)
                out,c=(reuse_search if mode=="reuse" else local_search)(filtered,edges,ix,arcs,counts)
            measurements[mode]=(out,c,pm,filtered,perf_counter_ns()-start)
        base,bm,bp,bf,bt=measurements["static"]
        reuse,rm,rp,rf,rt=measurements["reuse"]
        alt,am,ap,af,at=measurements["local"]
        assert bf==rf==af and bp==rp==ap and base==reuse==alt
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(alt)==partial
        assert status(alt,complete) in ("incomplete",status(expected,True))
        bw,rw,aw=map(work,(bm,rm,am))
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["static_work"]+=bw;m["reuse_work"]+=rw;m["local_work"]+=aw
        m["common_prop_work"]+=sum(bp[k] for k in PROP_KEYS)
        m["static_ns"]+=bt;m["reuse_ns"]+=rt;m["local_ns"]+=at
        m["selected"]+=int(am["hints"]>0);m["abstained"]+=int(am["hints"]==0)
        m["wins"]+=int(aw<bw);m["losses"]+=int(aw>bw);m["ties"]+=int(aw==bw)
        m["unsafe"]+=int(status(alt,complete) not in ("incomplete",status(expected,True)))
        for k in ("activated","avoided","hints","planning_checks"):m[k]+=am[k]
        if complete:assert expand(alt)==full
    assert complete and set(alt)==expected and [x.proofs for x in exs]==ref
    m["exact_final"]=1
    return dict(m)

def suite(seeds):
    by=defaultdict(list)
    for seed in seeds:
        for n in (3,4):
            for w in (4,8):
                for kind in WIDE_KINDS:by[kind].append(evaluate(*wide_fixture(seed,n,w,kind),seed))
        for n in SIZES:
            for profile in PROFILES:
                for kind in KINDS:by[kind].append(evaluate(*random_fixture(seed,n,profile,kind),seed))
    def summarize(rs):return {k:sum(r[k] for r in rs) for k in rs[0]}
    result={k:summarize(v) for k,v in by.items()}
    result["wide"]=summarize([r for k in WIDE_KINDS for r in by[k]])
    result["random"]=summarize([r for k in KINDS for r in by[k]])
    result["all"]=summarize([r for v in by.values() for r in v])
    a=result["all"];total=len(seeds)*54
    assert a["cases"]==a["exact_final"]==total
    assert a["checkpoints"]==a["exact_checkpoints"]==total*len(BUDGETS) and a["unsafe"]==0
    return result

def main():
    dev=suite(DEV_SEEDS);heldout=suite(HOLDOUT_SEEDS)
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),development=dev,heldout=heldout),sort_keys=True))
if __name__=="__main__":main()
