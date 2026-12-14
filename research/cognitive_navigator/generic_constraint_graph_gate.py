"""M14.7: generic variable-count typed binary constraint graphs."""
from collections import defaultdict
from itertools import product
from random import Random
import json
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-generic-constraint-graph-v1"
SEEDS=range(140701,140705)
SIZES=(2,3,4,5,6)
WIDTHS=(2,4)
KINDS=("chain","cycle","star","disconnected","parallel","local_only","conflict","historical","convergent","ambiguous")
BUDGETS=(4,16,64,256,1024)
PREDICATES=("belongs_to","located_at","connected_to")

def fixture(seed,n,width,kind):
    rng=Random(seed*1009+n*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    roots=[token() for _ in range(n)]
    ds=[[token() for _ in range(width)] for _ in roots]
    outside=token();rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"p{len(rows):06d}"))
    for i,r in enumerate(roots):
        for j,e in enumerate(ds[i]):
            h=token();add(r,"connected_to",h);add(h,TERMINAL,e)
            if kind=="convergent" and j==width-1:
                h=token();add(r,"connected_to",h);add(h,TERMINAL,e)
    if kind=="star":edges=[(0,i,"connected_to") for i in range(1,n)]
    elif kind=="disconnected":edges=[(i,i+1,"belongs_to") for i in range(n-1) if i!=n//2-1]
    else:
        edges=[(i,i+1,"belongs_to") for i in range(n-1)]
        if kind in ("cycle","local_only"):edges.append((n-1,0,"located_at"))
        if kind=="parallel":edges.append((0,1,"located_at"))
    for k,(i,j,p) in enumerate(edges):
        if kind=="local_only":
            for q in range(width):
                add(ds[i][q],p,ds[j][(q+int(k==len(edges)-1))%width])
            continue
        for q in range(width):
            x=ds[i][q];y=ds[j][q]
            selected=q==width-1 or kind=="ambiguous" and q==0
            if not selected:continue
            if kind=="conflict" and k==0:
                add(x,p,y,2);add(x,p,outside,2)
            elif kind=="historical" and k==0:
                add(x,p,outside,1);add(x,p,y,2)
            else:add(x,p,y)
            if kind=="convergent":add(x,p,y)
    rng.shuffle(edges)
    return rows,roots,edges

def build_index(records):
    ix=defaultdict(lambda:defaultdict(set))
    for s,p,o,w in records:ix[p,s][o].add(w)
    return ix

def expand(d):
    return {(key,fs) for key,parts in d.items() for fs in product(*parts)}

def independent(parts,edges,records):
    ds=[groups(p) for p in parts]
    out=set();comb=0
    for key in product(*(d.keys() for d in ds)):
        comb+=1
        factors=[ds[v][x] for v,x in enumerate(key)]
        for i,j,p in edges:
            ws={w for s,t,o,w in records if (s,t,o)==(key[i],p,key[j])}
            if not ws:break
            factors.append(ws)
        else:
            for fs in product(*factors):out.add((key,fs))
    return out,comb

def resolve(parts,edges,ix):
    ds=[groups(p) for p in parts];n=len(ds);incident=[[] for _ in ds]
    for k,(i,j,p) in enumerate(edges):
        if not (0<=i<n and 0<=j<n and i!=j):raise ValueError("invalid constraint")
        incident[i].append(k);incident[j].append(k)
    # Static minimum-domain order, degree tie-break, deterministic variable ID.
    order=sorted(range(n),key=lambda v:(len(ds[v]),-len(incident[v]),v))
    assign={};witness={};out={}
    m=dict(candidate_checks=0,constraint_probes=0,search_states=0,rejected=0,domain_entries=sum(map(len,ds)),incidences=2*len(edges))
    def visit(depth):
        m["search_states"]+=1
        if depth==n:
            key=tuple(assign[v] for v in range(n))
            out[key]=tuple(set(ds[v][key[v]]) for v in range(n))+tuple(set(witness[k]) for k in range(len(edges)))
            return
        v=order[depth]
        for value in sorted(ds[v]):
            m["candidate_checks"]+=1;assign[v]=value;added=[]
            for k in incident[v]:
                i,j,p=edges[k]
                if i not in assign or j not in assign:continue
                m["constraint_probes"]+=1
                ws=ix.get((p,assign[i]),{}).get(assign[j])
                if not ws:
                    m["rejected"]+=1;break
                witness[k]=ws;added.append(k)
            else:visit(depth+1)
            for k in added:del witness[k]
            del assign[v]
    visit(0)
    return out,m

def status(d,complete):
    if len(d)>=2:return "ambiguous"
    if not complete:return "incomplete"
    return "unique" if d else "unresolved"

def evaluate(seed,n,width,kind):
    rows,roots,edges=fixture(seed,n,width,kind);active=projection(core(rows))
    ref_parts=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,full_comb=independent(ref_parts,edges,records);expected={k for k,_ in full}
    if kind in ("local_only","conflict"):assert not expected
    elif kind=="ambiguous":assert len(expected)==2
    elif kind=="disconnected":assert len(expected)>=1
    else:assert len(expected)==1
    adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    exs=[SharedExplorer(adj,s) for s in roots]
    m=dict(cases=1,variables=n,constraints=len(edges),rows=len(rows),index_edge_reads=len(active),checkpoints=0,
        exact_checkpoint=0,exact_final=0,unsafe=0,partial=0,final_bindings=len(expected),expanded_witnesses=len(full),
        factor_entries=0,cartesian_combinations=0,final_cartesian_combinations=full_comb,
        candidate_checks=0,constraint_probes=0,search_states=0,rejected=0,domain_entries=0,incidences=0,
        final_candidate_checks=0,final_constraint_probes=0,forward=0,order_checks=0)
    prev=0
    for cap in BUDGETS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        d,counters=resolve(parts,edges,ix)
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert expand(d)==partial
        assert status(d,complete) in ("incomplete",status(expected,True))
        if complete:assert expand(d)==full
        combinations=1
        for p in parts:combinations*=len(groups(p))
        m["cartesian_combinations"]+=combinations
        for k,v in counters.items():m[k]+=v
        m["checkpoints"]+=1;m["exact_checkpoint"]+=1;m["partial"]+=int(not complete)
    assert complete and [x.proofs for x in exs]==ref_parts and set(d)==expected
    # Constraint-order metamorphism; witness slots must be restored to original order.
    perm=list(reversed(range(len(edges))))
    rev,_=resolve(ref_parts,[edges[k] for k in perm],ix)
    restored={key:fs[:n]+tuple(fs[n+perm.index(k)] for k in range(len(edges))) for key,fs in rev.items()}
    assert restored==d
    m.update(exact_final=1,order_checks=1,final_candidate_checks=counters["candidate_checks"],
        final_constraint_probes=counters["constraint_probes"],factor_entries=sum(sum(map(len,fs)) for fs in d.values()),
        forward=sum(x.inspected for x in exs))
    return m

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
    assert a["cases"]==a["exact_final"]==a["order_checks"]==400
    assert a["checkpoints"]==a["exact_checkpoint"]==2000 and a["unsafe"]==0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
