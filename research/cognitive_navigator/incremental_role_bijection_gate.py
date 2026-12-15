"""M16.10: incremental exact role bijection with early typed adjacency checks."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
from time import perf_counter_ns
from random import Random
from itertools import permutations
import json
from . import acquired_hierarchical_schema_gate as a
from . import third_generation_schema_gate as prev
from . import indexed_schema_recognition_gate as idx
from . import hierarchical_decomposition_gate as h
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer
from .generic_constraint_graph_gate import resolve,status
from .compositional_procedures_gate import Meter,Exhausted
from .global_conjunctive_budget_gate import CUTOFF

PROTOCOL="mcn-incremental-role-bijection-v1"
SEEDS=tuple(range(1610201,1610205))
KINDS=("nested_second","nested_pair","novel_chain","two_triangles","typed_triangle","unknown","cross","conflict","historical","novel_triangle")
ARMS=("exhaustive","incremental")
REPEATS=3

def incremental(schema,vertices,ks,edges,m):
    old=tuple(tuple(e) for e in schema["edges"]);local=[edges[k] for k in ks];n=len(vertices)
    m.charge("shape_checks")
    for _ in local:m.charge("shape_edges")
    for _ in vertices:m.charge("shape_roles")
    if a.shape(n,[(vertices.index(i),vertices.index(j),p) for i,j,p in local])!=a.shape(n,old):return None
    # Identical variable and candidate ordering to old mapper; never reorder.
    choices=[]
    for v in range(n):
        opts=[]
        for u in vertices:
            m.charge("role_checks")
            if a.signature(v,old)==a.signature(u,local):opts.append(u)
        choices.append(opts)
    # Pairwise predicate multisets include multiplicity AND absence of edges.
    source=defaultdict(Counter);target=defaultdict(Counter);slots_by_edge=defaultdict(list)
    for i,j,p in old:m.charge("source_pair_reads");source[i,j][p]+=1
    for k in ks:
        m.charge("edge_slot_reads");i,j,p=edges[k];target[i,j][p]+=1;slots_by_edge[i,j,p].append(k)
    empty=Counter();assignment=[];used=set()
    def equal(i,j,u,v):
        m.charge("pair_checks")
        return source.get((i,j),empty)==target.get((u,v),empty)
    def visit(v):
        m.charge("search_states")
        if v==n:return tuple(assignment)
        for u in choices[v]:
            m.charge("mapping_attempts")
            if u in used:m.charge("bijection_rejects");continue
            if not equal(v,v,u,u):m.charge("adjacency_rejects");continue
            for w,x in enumerate(assignment):
                if not equal(v,w,u,x) or not equal(w,v,x,u):break
            else:
                used.add(u);assignment.append(u);result=visit(v+1);assignment.pop();used.remove(u)
                if result is not None:return result
                continue
            m.charge("adjacency_rejects")
        return None
    mapping=visit(0)
    if mapping is None:return None
    # Same ordered edge-slot assignment and plan instantiation as baseline.
    used_slots=Counter();slots=[]
    for i,j,p in old:
        m.charge("edge_mapping_checks");e=(mapping[i],mapping[j],p);k=used_slots[e];used_slots[e]+=1
        slots.append(slots_by_edge[e][k])
    def instantiate(node):
        m.charge("instantiate_nodes")
        if node[0]=="leaf":
            for _ in node[1]+node[2]:m.charge("instantiate_slots")
            return ("leaf",tuple(sorted(mapping[v] for v in node[1])),tuple(slots[k] for k in node[2]))
        if node[0]=="separator":return ("separator",mapping[node[1]],tuple(instantiate(c) for c in node[2]))
        return ("product",tuple(instantiate(c) for c in node[1]))
    return instantiate(schema["plan"])

class Fast(prev.Indexed):
    def match(self,vs,ks,edges,m):
        k=idx.key(vs,ks,edges,m);m.charge("bucket_lookups")
        for s in self.lib.buckets.get(k,()):
            m.charge("schema_reads");m.charge("exact_match_calls")
            node=incremental(s,vs,ks,edges,m)
            if node is not None:
                m.charge("schema_hits");m.charge("gen"+str(s["generation"])+"_hits")
                return node,((self.ids[id(s)],s["generation"]),)
            m.charge("collision_rejects")
        return None,()

def control():
    def cycles(lengths):
        es=[];s=0
        for n in lengths:
            es.extend((s+i,s+(i+1)%n,"connected_to") for i in range(n));s+=n
        return tuple(es)
    graphs=[cycles(x) for x in ((6,),(3,3),(4,2),(2,2,2))]
    # Typed parallel edges and loops, directly testing mapper beyond library admission.
    graphs.extend([((0,1,"connected_to"),(0,1,"connected_to"),(1,2,"located_at"),(2,2,"connected_to")),
                   ((0,1,"connected_to"),(0,1,"located_at"),(1,2,"connected_to"),(2,2,"connected_to"))])
    audit=Counter();tot={a:Counter() for a in ARMS}
    for i,es in enumerate(graphs):
        n=max(max(x,y) for x,y,p in es)+1
        s=dict(n=n,edges=es,plan=("leaf",tuple(range(n)),tuple(range(len(es)))))
        for j,fs in enumerate(graphs):
            if max(max(x,y) for x,y,p in fs)+1!=n:continue
            for seed in (1610901,1610902):
                rng=Random(seed+i*17+j);perm=list(range(n));rng.shuffle(perm)
                target=[(perm[x],perm[y],p) for x,y,p in fs];rng.shuffle(target)
                # Independent brute permutation oracle, checks full directed edge multiset.
                truth=any(Counter((p[x],p[y],r) for x,y,r in es)==Counter(target) for p in permutations(range(n)))
                res=[]
                for arm,fn in (("exhaustive",a.schema_map),("incremental",incremental)):
                    m=Meter();out=fn(s,tuple(range(n)),tuple(range(len(target))),target,m)
                    assert (out is not None)==truth
                    if out is not None:a.validate(out,n,target)
                    tot[arm].update(m.m);tot[arm]["work"]+=m.total;res.append(out)
                assert res[0]==res[1]
                audit["pairs"]+=1;audit["accepted"]+=truth;audit["rejected"]+=not truth
                for cap in (4,32,128):
                    m=Meter(cap)
                    try:out=incremental(s,tuple(range(n)),tuple(range(len(target))),target,m)
                    except Exhausted:audit["budget_exhausted"]+=1
                    else:assert out==res[0]
                    assert m.total<=cap;audit["budget_checks"]+=1
    return dict(audit=dict(audit),summary={k:dict(v) for k,v in tot.items()})

def main():
    base,sha=idx.library_data()
    raw=Path(__file__).with_name("m16_9_frozen_third_generation.json").read_bytes()
    expanded=prev.load(json.loads(raw),base,sha)
    libs={"exhaustive":prev.Indexed(expanded),"incremental":Fast(expanded)}
    audit=Counter();tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS};records=[]
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=prev.fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            ex=[SharedExplorer(adj,r) for r in roots];packets=[x.advance(4) for x in ex]
            states=[("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)]
            for phase,parts,complete in states:
                expected=partial_truth(truth,parts);assert resolve(parts,edges,ix)[0]==expected
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+len(phase)).shuffle(order);res={};plans={}
                    for arm in order:
                        out,ok,m,node,parents=prev.solve(parts,edges,ix,arm,libs[arm])
                        assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[arm]=m;plans[arm]=(node,parents);tot[rep][arm].update(m)
                    assert plans["exhaustive"]==plans["incremental"]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for arm in ARMS:strata[kind][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=res))
            audit["cases"]+=1;audit["positive"]+=bool(truth);audit["final_bindings"]+=len(truth)
            audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
            for cap in (16,64,256,1024):
                out,ok,m,_,_=prev.solve(refs,edges,ix,"incremental",libs["incremental"],cap)
                assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,edges)
            out,ok,_,_,_=prev.solve(nr,edges,ni,"incremental",libs["incremental"]);assert ok and out==nt
            audit["updates"]+=1;audit["changed_result"]+=nt!=truth
            perm=list(reversed(range(len(edges))))
            out,ok,_,_,_=prev.solve(refs,[edges[k] for k in perm],ix,"incremental",libs["incremental"])
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(edges))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z=summary["incremental"];b=summary["exhaustive"];ctrl=control()
    gate=dict(exact=True,identical_plans=True,abstention=True,updates=True,reordered=True,collision_control=True,
        work_gain=z["work"]<=.8*b["work"],latency_gain=z["ns"]<=.9*b["ns"],
        mapping_gain=z["mapping_attempts"]<=.2*b["mapping_attempts"],
        stratum_no_regression=all(v["incremental"]["work"]<=1.1*v["exhaustive"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        library_sha256=sha256(raw).hexdigest(),audit=dict(audit),summary=summary,strata=strata,rounds=tot,records=records,
        control=ctrl,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS,unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

