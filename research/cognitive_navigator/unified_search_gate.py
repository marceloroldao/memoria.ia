"""M14.15: unified search, no duplicate fallback setup."""
from collections import defaultdict
from time import perf_counter_ns
from hashlib import sha256
from pathlib import Path
import json
from .local_support_selection_gate import local_search,wide_fixture,random_fixture,WIDE_KINDS,KINDS,PROFILES,SIZES
from .conservative_abstention_gate import prune_metadata
from .reused_ac3_support_gate import reuse_search,PROP_KEYS
from .lazy_indexed_selection_gate import search,work,BUDGETS
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import build_index,expand,independent,status
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-unified-search-v1"
DEV_SEEDS=(141001,141002)
HOLDOUT_SEEDS=(141503,141509,141521)

def unified(parts,edges,ix,arcs,counts):
    ds=[groups(p) for p in parts];n=len(ds)
    incident=[[] for _ in ds]
    for k,(i,j,p) in enumerate(edges):
        incident[i].append(k);incident[j].append(k)
    order=sorted(range(n),key=lambda v:(len(ds[v]),-len(incident[v]),v))
    rank={v:i for i,v in enumerate(order)}
    m=dict(candidate_checks=0,constraint_probes=0,search_states=0,
           planning_checks=2*len(edges),index_probes=0,target_visits=0,activated=0,avoided=0,hints=0)
    assign={};witness={};out={};providers={}
    # Frozen selection rule from M14.14, first qualifying edge in input order.
    # Bind candidate providers during planning. No second setup or global fallback.
    for v in order:
        m["planning_checks"]+=1
        hint=None
        if len(ds[v])>=3:
            for k in incident[v]:
                m["planning_checks"]+=1
                i,j,p=edges[k];u=j if i==v else i
                if rank[u]>=rank[v] or not ds[u]:continue
                if 2*counts[k]<=len(ds[u])*len(ds[v]):
                    hint=(u,arcs[2*k+int(u==j)][2]);break
        if hint is not None:
            m["hints"]+=1
            u,support=hint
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
        modes=("static","reuse","local","unified");shift=(seed+cap+n)%4
        for mode in modes[shift:]+modes[:shift]:
            start=perf_counter_ns()
            if mode=="static":
                filtered,pm=prune(parts,edges,ix);out,c=search(filtered,edges,ix,False)
            else:
                filtered,pm,arcs,counts,_=prune_metadata(parts,edges,ix)
                out,c={"reuse":reuse_search,"local":local_search,"unified":unified}[mode](filtered,edges,ix,arcs,counts)
            measurements[mode]=(out,c,pm,filtered,perf_counter_ns()-start)
        base,bm,bp,bf,bt=measurements["static"]
        alt,am,ap,af,at=measurements["unified"]
        for mode,(out,c,pm,filtered,ns) in measurements.items():
            assert out==base and pm==bp and filtered==bf
            m[mode+"_work"]+=work(c);m[mode+"_ns"]+=ns
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(alt)==partial
        assert status(alt,complete) in ("incomplete",status(expected,True))
        bw,aw=work(bm),work(am)
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["common_prop_work"]+=sum(bp[k] for k in PROP_KEYS)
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
    assert (dev["all"]["static_work"],dev["all"]["reuse_work"],dev["all"]["local_work"])==(287294,272076,277352)
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),development=dev,heldout=heldout),sort_keys=True))
if __name__=="__main__":main()
