"""M14.11: reuse AC-3 support maps for bidirectional candidate restriction."""
from collections import defaultdict,deque
from time import perf_counter_ns
import json
from .lazy_indexed_selection_gate import fixture, KINDS, NEW, BUDGETS, SEEDS, search as lazy_search, work as lazy_work
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import build_index, resolve, expand, independent, status
from .latest_slot_recovery_gate import core, projection
from .conjunctive_goals_gate import SharedExplorer, groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference, TRANSIT, TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-reused-ac3-support-v1"
PROP_KEYS=("domain_entries","index_lookups","relation_target_visits","support_pairs","queue_pushes","queue_pops","domain_scans","support_checks","proof_filter_visits")

def prune_with_support(parts,edges,ix):
    domains=[set(groups(p)) for p in parts]
    m=dict(domain_entries=sum(map(len,domains)),index_lookups=0,relation_target_visits=0,
           support_pairs=0,queue_pushes=0,queue_pops=0,domain_scans=0,
           support_checks=0,removed=0,proof_filter_visits=0)
    arcs=[];incoming=[[] for _ in domains];counts=[]
    for i,j,p in edges:
        before=m["support_pairs"]
        f=defaultdict(set);r=defaultdict(set)
        for x in sorted(domains[i]):
            m["index_lookups"]+=1
            for y in ix.get((p,x),{}):
                m["relation_target_visits"]+=1
                if y in domains[j]:
                    f[x].add(y);r[y].add(x);m["support_pairs"]+=1
        counts.append(m["support_pairs"]-before)
        for a,b,support in ((i,j,f),(j,i,r)):
            incoming[b].append(len(arcs));arcs.append((a,b,support))
    queue=deque(range(len(arcs)));pending=set(queue);m["queue_pushes"]=len(arcs)
    while queue:
        k=queue.popleft();pending.remove(k);m["queue_pops"]+=1
        i,j,support=arcs[k];remove=[]
        for x in sorted(domains[i]):
            m["domain_scans"]+=1
            for y in sorted(support.get(x,())):
                m["support_checks"]+=1
                if y in domains[j]:break
            else:remove.append(x)
        if remove:
            domains[i].difference_update(remove);m["removed"]+=len(remove)
            for other in incoming[i]:
                if other not in pending:
                    queue.append(other);pending.add(other);m["queue_pushes"]+=1
    filtered=[]
    for p,d in zip(parts,domains):
        m["proof_filter_visits"]+=len(p)
        filtered.append({(e,path) for e,path in p if e in d})
    assert m["removed"]==m["domain_entries"]-sum(map(len,domains))
    return filtered,m,arcs,counts

def reuse_search(parts,edges,ix,arcs,counts):
    ds=[groups(p) for p in parts];n=len(ds)
    incident=[[] for _ in ds]
    for k,(i,j,p) in enumerate(edges):
        incident[i].append(k);incident[j].append(k)
    order=sorted(range(n),key=lambda v:(len(ds[v]),-len(incident[v]),v))
    rank={v:i for i,v in enumerate(order)}
    # Counts refer to pre-AC3 observed domains. They conservatively overestimate
    # remaining support cardinality. Hints are never used to assert completeness.
    m=dict(candidate_checks=0,constraint_probes=0,search_states=0,
           planning_checks=2*len(edges),index_probes=0,target_visits=0,activated=0,avoided=0)
    hints={}
    for v in order:
        m["planning_checks"]+=1
        if len(ds[v])<4:continue
        best=None
        for k in incident[v]:
            m["planning_checks"]+=1
            i,j,p=edges[k];u=j if i==v else i
            if rank[u]>=rank[v] or not ds[u]:continue
            # Frozen threshold: average upper-bound support <= half domain.
            if 2*counts[k]>len(ds[u])*len(ds[v]):continue
            if best is None or counts[k]*len(ds[best[1]])<best[0]*len(ds[u]):
                support=arcs[2*k+int(u==j)][2]
                best=(counts[k],u,support)
        if best is not None:hints[v]=(best[1],best[2])
    assign={};witness={};out={}
    # Bind one provider per variable at plan time; no per-state planning
    # for unhinted domains. Charge hinted lookup and all membership visits.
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
            # Same sorting frequency as the static baseline.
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

def evaluate(seed,n,w,kind):
    rows,roots,edges=fixture(seed,n,w,kind)
    active=projection(core(rows));adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    ref=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records);expected={key for key,_ in full}
    exs=[SharedExplorer(adj,s) for s in roots]
    m=defaultdict(int,cases=1);prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        measurements={}
        modes=("static","lazy","reuse");shift=(seed+cap+n+w)%3
        for mode in modes[shift:]+modes[:shift]:
            start=perf_counter_ns()
            if mode=="reuse":
                filtered,pm,arcs,counts=prune_with_support(parts,edges,ix)
                out,c=reuse_search(filtered,edges,ix,arcs,counts)
            else:
                filtered,pm=prune(parts,edges,ix)
                out,c=lazy_search(filtered,edges,ix,mode=="lazy")
            elapsed=perf_counter_ns()-start
            measurements[mode]=(out,c,pm,filtered,elapsed)
        base,bm,bp,bf,bt=measurements["static"]
        lazy,lm,lp,lf,lt=measurements["lazy"]
        alt,am,ap,af,at=measurements["reuse"]
        assert bf==lf==af and bp==lp==ap
        assert base==lazy==alt
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(alt)==partial
        assert status(alt,complete) in ("incomplete",status(expected,True))
        bw,lw,aw=map(lazy_work,(bm,lm,am));pw=sum(bp[k] for k in PROP_KEYS)
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["static_work"]+=bw;m["lazy_work"]+=lw;m["reuse_work"]+=aw;m["common_prop_work"]+=pw
        m["static_ns"]+=bt;m["lazy_ns"]+=lt;m["reuse_ns"]+=at
        m["wins"]+=int(aw<bw);m["losses"]+=int(aw>bw);m["ties"]+=int(aw==bw)
        m["unsafe"]+=int(status(alt,complete) not in ("incomplete",status(expected,True)))
        for k,v in am.items():m["reuse_"+k]+=v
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
    assert a["static_work"]==289482 and a["lazy_work"]==300070
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))
if __name__=="__main__":main()
