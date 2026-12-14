"""M14.13: conservative abstention before AC3 support reuse.
Frozen rule: all surviving domains >=4 and some binary support density <=1/3.
No labels, reference answers, or timing enter the decision.
"""
from collections import defaultdict,deque
from time import perf_counter_ns
from hashlib import sha256
from pathlib import Path
import json
from .heldout_heterogeneous_graphs_gate import fixture,KINDS,PROFILES,SIZES,SEEDS as DEV_SEEDS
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

PROTOCOL="mcn-conservative-abstention-v1"
HOLDOUT_SEEDS=(141301,141307,141311,141313,141317)

def prune_metadata(parts,edges,ix):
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
    return filtered,m,arcs,counts,domains

def decide(domains,edges,counts):
    charged=0
    for d in domains:
        charged+=1
        if len(d)<4:return False,charged
    for k,(i,j,p) in enumerate(edges):
        charged+=1
        if 3*counts[k]<=len(domains[i])*len(domains[j]):
            return True,charged
    return False,charged

def adaptive(parts,edges,ix):
    filtered,pm,arcs,counts,domains=prune_metadata(parts,edges,ix)
    selected,decision=decide(domains,edges,counts)
    if selected:
        out,c=reuse_search(filtered,edges,ix,arcs,counts)
        # reuse_search already charges 2*edges for support metadata.
    else:
        out,c=search(filtered,edges,ix,False)
        decision+=2*len(edges)
    return out,c,pm,filtered,decision,selected

def evaluate(seed,n,profile,kind):
    rows,roots,edges=fixture(seed,n,profile,kind)
    active=projection(core(rows));adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    ref=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records);expected={key for key,_ in full}
    if kind=="frustrated_cycle":assert not expected
    else:assert expected
    exs=[SharedExplorer(adj,s) for s in roots]
    m=defaultdict(int,cases=1,final_bindings=len(expected));prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        measurements={}
        modes=("static","reuse","adaptive");shift=(seed+cap+n)%3
        for mode in modes[shift:]+modes[:shift]:
            start=perf_counter_ns()
            if mode=="adaptive":
                out,c,pm,filtered,decision,selected=adaptive(parts,edges,ix)
            elif mode=="reuse":
                filtered,pm,arcs,counts,_=prune_metadata(parts,edges,ix)
                out,c=reuse_search(filtered,edges,ix,arcs,counts)
                decision=0;selected=True
            else:
                filtered,pm=prune(parts,edges,ix)
                out,c=search(filtered,edges,ix,False)
                decision=0;selected=False
            measurements[mode]=(out,c,pm,filtered,perf_counter_ns()-start,decision,selected)
        base,bm,bp,bf,bt,_,_=measurements["static"]
        reuse,rm,rp,rf,rt,_,_=measurements["reuse"]
        alt,am,ap,af,at,dc,selected=measurements["adaptive"]
        assert bf==rf==af and bp==rp==ap and base==reuse==alt
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(alt)==partial
        assert status(alt,complete) in ("incomplete",status(expected,True))
        bw,rw,aw=work(bm),work(rm),work(am)+dc
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["static_work"]+=bw;m["reuse_work"]+=rw;m["adaptive_work"]+=aw
        m["decision_work"]+=dc;m["common_prop_work"]+=sum(bp[k] for k in PROP_KEYS)
        m["static_ns"]+=bt;m["reuse_ns"]+=rt;m["adaptive_ns"]+=at
        m["selected"]+=int(selected);m["abstained"]+=int(not selected)
        m["wins"]+=int(aw<bw);m["losses"]+=int(aw>bw);m["ties"]+=int(aw==bw)
        m["unsafe"]+=int(status(alt,complete) not in ("incomplete",status(expected,True)))
        m["partial"]+=int(not complete)
        if complete:assert expand(alt)==full
    assert complete and set(alt)==expected and [x.proofs for x in exs]==ref
    m["exact_final"]=1
    return dict(m)

def suite(seeds):
    by=defaultdict(list)
    for seed in seeds:
        for n in SIZES:
            for profile in PROFILES:
                for kind in KINDS:by[kind].append(evaluate(seed,n,profile,kind))
    def summarize(rs):return {k:sum(r[k] for r in rs) for k in rs[0]}
    result={k:summarize(v) for k,v in by.items()}
    result["all"]=summarize([r for v in by.values() for r in v])
    a=result["all"];total=len(seeds)*len(SIZES)*len(PROFILES)*len(KINDS)
    assert a["cases"]==a["exact_final"]==total
    assert a["checkpoints"]==a["exact_checkpoints"]==total*len(BUDGETS) and a["unsafe"]==0
    return result

def main():
    dev=suite(DEV_SEEDS);heldout=suite(HOLDOUT_SEEDS)
    assert (dev["all"]["static_work"],dev["all"]["reuse_work"])==(173581,178497)
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),development=dev,heldout=heldout),sort_keys=True))
if __name__=="__main__":main()
