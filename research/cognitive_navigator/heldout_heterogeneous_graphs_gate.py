"""M14.12: held-out heterogeneous graph benchmark, frozen solvers."""
from collections import defaultdict
from random import Random
from time import perf_counter_ns
from itertools import combinations
import json
from .reused_ac3_support_gate import prune_with_support,reuse_search,PROP_KEYS
from .lazy_indexed_selection_gate import search,work,BUDGETS
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import build_index,expand,independent,status
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-heldout-heterogeneous-graphs-v1"
SEEDS=(141201,141203,141207,141211)
KINDS=("sparse_planted","mixed_density","dense_random","frustrated_cycle","disconnected_irregular")
SIZES=(3,4,5)
PROFILES=("narrow","wide")

def fixture(seed,n,profile,kind):
    rng=Random(seed*1009+n*97+PROFILES.index(profile)*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    widths=[rng.randint(2,4) if profile=="narrow" else rng.randint(3,6) for _ in range(n)]
    roots=[token() for _ in range(n)]
    ds=[[token() for _ in range(w)] for w in widths]
    rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id=f"p{len(rows):06d}"))
    for root,ends in zip(roots,ds):
        for e in ends:
            h=token();add(root,"connected_to",h);add(h,TERMINAL,e)
    perm=list(range(n));rng.shuffle(perm)
    pairs=[(perm[i],perm[i+1]) for i in range(n-1)]
    if kind=="frustrated_cycle":pairs.append((perm[-1],perm[0]))
    elif kind=="disconnected_irregular":pairs.pop(n//2-1)
    else:
        used={frozenset(x) for x in pairs}
        for i,j in combinations(range(n),2):
            if frozenset((i,j)) not in used and rng.random()<0.45:pairs.append((i,j))
    edges=[]
    for k,(i,j) in enumerate(pairs):
        if rng.random()<0.5:i,j=j,i
        p="connected_to"  # multivalued relation; functional slots would suppress alternatives
        edges.append((i,j,p))
        if kind=="frustrated_cycle":
            # Equality on a binary label along a cycle, with one inverted edge.
            # All values have local support, but no global assignment exists.
            for x,a in enumerate(ds[i]):
                for y,b in enumerate(ds[j]):
                    if ((x%2) ^ (y%2))==int(k==len(pairs)-1):add(a,p,b)
        else:
            density={"sparse_planted":0.15,"mixed_density":rng.choice((0.1,0.35,0.8,1.0)),
                     "dense_random":0.85,"disconnected_irregular":0.4}[kind]
            for x,a in enumerate(ds[i]):
                for y,b in enumerate(ds[j]):
                    if (x==y==0) or rng.random()<density:add(a,p,b)
    rng.shuffle(edges)
    return rows,roots,edges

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
    m=defaultdict(int,cases=1,final_bindings=len(expected),final_witnesses=len(full));prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        measurements={}
        modes=("static","lazy","reuse");shift=(seed+cap+n)%3
        for mode in modes[shift:]+modes[:shift]:
            start=perf_counter_ns()
            if mode=="reuse":
                filtered,pm,arcs,counts=prune_with_support(parts,edges,ix)
                out,c=reuse_search(filtered,edges,ix,arcs,counts)
            else:
                filtered,pm=prune(parts,edges,ix)
                out,c=search(filtered,edges,ix,mode=="lazy")
            elapsed=perf_counter_ns()-start
            measurements[mode]=(out,c,pm,filtered,elapsed)
        base,bm,bp,bf,bt=measurements["static"]
        lazy,lm,lp,lf,lt=measurements["lazy"]
        alt,am,ap,af,at=measurements["reuse"]
        assert bf==lf==af and bp==lp==ap and base==lazy==alt
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(alt)==partial
        assert status(alt,complete) in ("incomplete",status(expected,True))
        bw,lw,aw=map(work,(bm,lm,am))
        m["checkpoints"]+=1;m["exact_checkpoints"]+=1
        m["static_work"]+=bw;m["lazy_work"]+=lw;m["reuse_work"]+=aw
        m["common_prop_work"]+=sum(bp[k] for k in PROP_KEYS)
        m["static_ns"]+=bt;m["lazy_ns"]+=lt;m["reuse_ns"]+=at
        m["wins"]+=int(aw<bw);m["losses"]+=int(aw>bw);m["ties"]+=int(aw==bw)
        m["unsafe"]+=int(status(alt,complete) not in ("incomplete",status(expected,True)))
        m["partial"]+=int(not complete)
        m["avoided"]+=am["avoided"]
        if complete:assert expand(alt)==full
    assert complete and set(alt)==expected and [x.proofs for x in exs]==ref
    m["exact_final"]=1
    return dict(m)

def main():
    by=defaultdict(list)
    for seed in SEEDS:
        for n in SIZES:
            for profile in PROFILES:
                for kind in KINDS:by[kind].append(evaluate(seed,n,profile,kind))
    def summarize(rs):return {k:sum(r[k] for r in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in by.items()}
    summary["all"]=summarize([r for v in by.values() for r in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==120 and a["checkpoints"]==a["exact_checkpoints"]==600 and a["unsafe"]==0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))
if __name__=="__main__":main()
