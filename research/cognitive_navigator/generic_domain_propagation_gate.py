"""M14.8: arc-consistency filtering before generic structural search."""
from collections import defaultdict,deque
from random import Random
import json
from .generic_constraint_graph_gate import fixture as prior_fixture,KINDS as PRIOR_KINDS,SIZES,WIDTHS,BUDGETS,build_index,independent,resolve,expand,status
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-generic-domain-propagation-v1"
SEEDS=range(140801,140805)
KINDS=PRIOR_KINDS+("dense_compatible","late_contradiction")

def fixture(seed,n,width,kind):
    if kind in PRIOR_KINDS:return prior_fixture(seed,n,width,kind)
    rng=Random(seed*1009+n*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    roots=[token() for _ in range(n)];ds=[[token() for _ in range(width)] for _ in roots];rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id=f"p{len(rows):06d}"))
    for root,ends in zip(roots,ds):
        for e in ends:
            h=token();add(root,"connected_to",h);add(h,TERMINAL,e)
    edges=[(i,i+1,"connected_to") for i in range(n-1)]
    for i,j,p in edges:
        for x in ds[i]:
            for y in ds[j]:add(x,p,y)
    if kind=="late_contradiction":
        edges.append((n-2,n-1,"located_at"))
        for x in ds[n-2]:add(x,"located_at",token())
    rng.shuffle(edges)
    return rows,roots,edges

def prune(parts,edges,ix):
    """AC-3 on observed domains only. No global claim from partial domains."""
    domains=[set(groups(p)) for p in parts]
    m=dict(domain_entries=sum(map(len,domains)),index_lookups=0,relation_target_visits=0,
           support_pairs=0,queue_pushes=0,queue_pops=0,domain_scans=0,
           support_checks=0,removed=0,proof_filter_visits=0)
    arcs=[];incoming=[[] for _ in domains]
    for i,j,p in edges:
        f=defaultdict(set);r=defaultdict(set)
        for x in sorted(domains[i]):
            m["index_lookups"]+=1
            for y in ix.get((p,x),{}):
                m["relation_target_visits"]+=1
                if y in domains[j]:
                    f[x].add(y);r[y].add(x);m["support_pairs"]+=1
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
    return filtered,m

def evaluate(seed,n,width,kind):
    rows,roots,edges=fixture(seed,n,width,kind);active=projection(core(rows))
    ref_parts=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,comb=independent(ref_parts,edges,records)
    expected={k for k,_ in full}
    if kind=="dense_compatible":assert len(expected)==width**n
    if kind in ("late_contradiction","local_only","conflict"):assert not expected
    adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    exs=[SharedExplorer(adj,s) for s in roots]
    m=defaultdict(int,cases=1,variables=n,constraints=len(edges),rows=len(rows),
                  index_edge_reads=len(active),final_cartesian=comb,final_bindings=len(expected),
                  expanded_witnesses=len(full))
    prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        base,bm=resolve(parts,edges,ix)
        filtered,pm=prune(parts,edges,ix)
        improved,im=resolve(filtered,edges,ix)
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert base==improved and expand(improved)==partial
        assert status(improved,complete) in ("incomplete",status(expected,True))
        if complete:assert expand(improved)==full
        for prefix,counters in (("base_",bm),("filtered_",im),("propagation_",pm)):
            for k,v in counters.items():m[prefix+k]+=v
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["partial"]+=int(not complete);m["pruned_checkpoints"]+=int(pm["removed"]>0)
        m["unsafe"]+=int(status(improved,complete) not in ("incomplete",status(expected,True)))
    assert complete and [x.proofs for x in exs]==ref_parts and set(improved)==expected
    if kind=="local_only":assert pm["removed"]==0
    if kind=="dense_compatible":assert pm["removed"]==0
    if kind=="late_contradiction":assert pm["removed"]==n*width
    m["exact_final"]=1;m["forward"]=sum(x.inspected for x in exs)
    for prefix,counters in (("final_base_",bm),("final_filtered_",im),("final_propagation_",pm)):
        for k,v in counters.items():m[prefix+k]+=v
    return dict(m)

def main():
    by=defaultdict(list)
    for seed in SEEDS:
        for n in SIZES:
            for width in WIDTHS:
                for kind in KINDS:by[kind].append(evaluate(seed,n,width,kind))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in by.items()}
    summary["all"]=summarize([x for v in by.values() for x in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==480
    assert a["checkpoints"]==a["exact_checkpoints"]==2400 and a["unsafe"]==0
    assert a["propagation_removed"]>0 and a["pruned_checkpoints"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
