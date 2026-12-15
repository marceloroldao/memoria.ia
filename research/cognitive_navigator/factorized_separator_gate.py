"""M16.4: separator semijoin and factorized intermediate binding relations."""
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from hashlib import sha256
from statistics import median
from random import Random
from time import perf_counter_ns
import json,tracemalloc
from . import hierarchical_decomposition_gate as h
from . import compiled_decomposition_gate as c
from . import conditioned_intermediate_gate as prev
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .variable_route_discovery_gate import TERMINAL
from .compositional_procedures_gate import Meter,Exhausted

PROTOCOL="mcn-factorized-separator-v1"
SEEDS=tuple(range(164101,164107))
KINDS=("star","bowtie","chain","disconnected","cycle","dense","conflict","wide_hub","nested","late_empty")
ARMS=("global","compiled","indexed","factorized")
CAPS=h.CAPS
REPEATS=3

def fixture(seed,kind):
    if kind!="late_empty":return prev.fixture(seed,kind)
    rows,roots,edges=prev.fixture(seed,"wide_hub")
    # Remove all witnesses of one branch constraint, retain all root domains.
    # The semijoin must reject the conjunction, not emit other local solutions.
    p=edges[-1][2];i,j,_=edges[-1]
    # Reconstruct declared root endpoints by their two-edge paths from the fixture.
    def domain(root):
        mids={r["object"] for r in rows if r["subject"]==root and r["predicate"]=="connected_to"}
        return {r["object"] for r in rows if r["subject"] in mids and r["predicate"]==TERMINAL}
    left,right=domain(roots[i]),domain(roots[j])
    rows=[r for r in rows if not (r["subject"] in left and r["object"] in right and r["predicate"]==p)]
    return rows,roots,edges

def meta(node,m,cache):
    m.charge("metadata_nodes")
    if node[0]=="leaf":vs=frozenset(node[1])
    else:
        children=node[2] if node[0]=="separator" else node[1]
        vs=frozenset().union(*(meta(ch,m,cache) for ch in children))
    for _ in vs:m.charge("metadata_vertices")
    cache[node]=vs;return vs

def expression(tag,children,m):
    m.charge("expression_nodes")
    for _ in children:m.charge("expression_refs")
    return (tag,tuple(children))

def build(node,boundary,ds,edges,ix,m,cache):
    """Map boundary bindings to an exact sum-of-products expression.
    A child retains boundary variables needed by its parent; its other
    assignments remain in local rows. Only boundary keys are joined here.
    """
    m.charge("procedure_calls");kind=node[0]
    if kind=="leaf":
        by=defaultdict(list)
        for row in h.leaf(node[1],node[2],ds,edges,ix,{},m):
            key=[]
            for v,x in row:
                m.charge("boundary_reads")
                if v in boundary:key.append((v,x))
            m.charge("local_row_refs");by[tuple(key)].append(row)
        return {key:expression("rows",rs,m) for key,rs in by.items()}
    children=node[2] if kind=="separator" else node[1]
    sep=node[1] if kind=="separator" else None
    tables=[];common=None
    for child in children:
        cb=(boundary|({sep} if sep is not None else set()))&cache[child]
        for _ in cache[child]:m.charge("boundary_contract_reads")
        rel=build(child,frozenset(cb),ds,edges,ix,m,cache)
        if not rel:return {}
        by=defaultdict(list)
        for key,expr in rel.items():
            m.charge("index_rows")
            value=None
            for v,x in key:
                m.charge("index_binding_reads")
                if v==sep:value=x
            if sep is not None:assert value is not None
            by[value].append((key,expr))
        if common is None:common=set(by)
        else:
            new=set()
            for x in common:
                m.charge("index_intersections")
                if x in by:new.add(x)
            common=new
        if not common:return {}
        tables.append(by)
    out=defaultdict(list)
    for x in sorted(common,key=str):
        m.charge("composition_contexts")
        choices=[]
        for by in tables:m.charge("separator_lookups");choices.append(by[x])
        for combo in product(*choices):
            m.charge("boundary_combinations");merged={};exprs=[]
            for key,expr in combo:
                exprs.append(expr)
                for v,val in key:
                    m.charge("key_binding_reads")
                    # Subtrees overlap only on the fixed separator.
                    assert v not in merged or merged[v]==val
                    merged[v]=val
            key=tuple(sorted((v,val) for v,val in merged.items() if v in boundary))
            for _ in merged:m.charge("key_projection_reads")
            assert set(v for v,_ in key)==boundary
            out[key].append(expression("product",exprs,m))
    return {key:exprs[0] if len(exprs)==1 else expression("union",exprs,m) for key,exprs in out.items()}

def expand(expr,assign,m):
    """Stream complete assignments; do not allocate intermediate Cartesian rows."""
    m.charge("expand_nodes");kind,children=expr
    if kind=="rows":
        for row in children:
            m.charge("expand_rows");added=[]
            for v,x in row:
                m.charge("expand_binding_reads")
                if v in assign:assert assign[v]==x
                else:assign[v]=x;added.append(v)
            yield None
            for v in added:del assign[v]
    elif kind=="union":
        for ch in children:yield from expand(ch,assign,m)
    else:
        def visit(i):
            m.charge("expand_product_states")
            if i==len(children):yield None;return
            for _ in expand(children[i],assign,m):yield from visit(i+1)
        yield from visit(0)

def solve(parts,edges,ix,mode,slot,cap=None):
    if mode!="factorized":return prev.solve(parts,edges,ix,mode,slot,cap)
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped]
        for p in parts:
            for _ in p:m.charge("input_proofs")
        node=slot.get(len(ds),edges,m);cache={};meta(node,m,cache)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        rel=build(node,frozenset(),ds,edges,ix,m,cache);out={}
        if rel:
            assert set(rel)=={()}
            assign={}
            for _ in expand(rel[()],assign,m):
                key=tuple(assign[i] for i in range(len(ds)))
                for _ in key:m.charge("final_binding_reads")
                assert len(key)==len(ds) and key not in out
                factors=[]
                for i,v in enumerate(key):
                    m.charge("witness_reads");factors.append(set(grouped[i][v]))
                for i,j,pred in edges:
                    m.charge("witness_reads");ws=ix.get((pred,key[i]),{}).get(key[j]);assert ws
                    factors.append(set(ws))
                m.charge("result_emissions");out[key]=tuple(factors)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
            bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values()))
    except Exhausted:return {},False,dict(m.m,work=m.total)

def main():
    totals=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};audit=Counter();records=[];mem={a:[] for a in ARMS}
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            if kind in ("conflict","late_empty"):assert not truth
            for rep in range(REPEATS):
                slots={a:c.PlanSlot() for a in ARMS};ex=[SharedExplorer(adj,r) for r in roots];last=0
                for cap in CAPS:
                    packets=[x.advance(cap-last) for x in ex];last=cap
                    parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
                    expected=partial_truth(truth,parts);res={}
                    if rep==0:assert resolve(parts,edges,ix)[0]==expected
                    order=list(ARMS);Random(seed*31+cap+rep).shuffle(order)
                    for a in order:
                        out,ok,m=solve(parts,edges,ix,a,slots[a]);assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[a]=m;totals[rep][a].update(m)
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for a in ARMS:strata[kind][a].update(res[a])
                        records.append(dict(seed=seed,kind=kind,cap=cap,complete=complete,arms=res))
                assert complete and parts==refs
                if rep==0:
                    audit["cases"]+=1;audit["positive"]+=bool(truth)
                    audit["final_bindings"]+=len(truth);audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                    for a in ARMS:
                        tracemalloc.start()
                        out,ok,_=solve(refs,edges,ix,a,slots[a])
                        _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
                        assert ok and out==truth;mem[a].append(peak)
                    for budget in (16,64,256,1024):
                        out,ok,m=solve(refs,edges,ix,"factorized",slots["factorized"],budget)
                        assert m["work"]<=budget and (out==truth if ok else not out)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                    eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
                    changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                    ni,_,nr,nt=prepare(changed,roots,edges)
                    audit["snapshot_changes"]+=1;audit["changed_result"]+=nt!=truth
                    out,ok,m=solve(nr,edges,ni,"factorized",slots["factorized"])
                    assert ok and out==nt and m["plan_hits"]==1;audit["fresh_snapshot_checks"]+=1
                    perm=list(reversed(range(len(edges))))
                    out,ok,m=solve(refs,[edges[k] for k in perm],ix,"factorized",slots["factorized"])
                    restored={key:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(k)] for k in range(len(edges))) for key,fs in out.items()}
                    assert ok and restored==truth and m["plan_invalidations"]==1;audit["topology_checks"]+=1
    summary={a:{k:median([r[a][k] for r in totals]) for k in sorted(set().union(*(set(r[a]) for r in totals)))} for a in ARMS}
    memory={a:dict(median_peak_bytes=median(v),max_peak_bytes=max(v),cases=len(v)) for a,v in mem.items()}
    z=summary["factorized"];g=summary["global"];i=summary["indexed"]
    gate=dict(exact=True,abstention=True,fresh_snapshot=True,topology_invalidation=True,
        factorization_exercised=z.get("expression_nodes",0)>0,semijoin_exercised=z.get("index_intersections",0)>0,
        work_vs_indexed=z["work"]<=.95*i["work"],work_vs_global=z["work"]<=.95*g["work"],
        latency_vs_indexed=z["ns"]<=.95*i["ns"],latency_vs_global=z["ns"]<=.95*g["ns"],
        memory_vs_indexed=memory["factorized"]["median_peak_bytes"]<=.95*memory["indexed"]["median_peak_bytes"],
        stratum_no_regression=all(v["factorized"]["work"]<=1.1*v["global"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        audit=dict(audit),summary=summary,strata=strata,rounds=totals,records=records,memory=memory,
        memory_raw=mem,repeats=REPEATS,gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

