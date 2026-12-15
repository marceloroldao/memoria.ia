"""M16.3: exact conditioned intermediate relations, query-local lifetime."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
from random import Random
from time import perf_counter_ns
import json,tracemalloc
from . import hierarchical_decomposition_gate as h
from . import compiled_decomposition_gate as c
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .variable_route_discovery_gate import TERMINAL
from .compositional_procedures_gate import Meter,Exhausted

PROTOCOL="mcn-conditioned-intermediate-relations-v1"
SEEDS=tuple(range(163101,163107))
KINDS=("star","bowtie","chain","disconnected","cycle","dense","conflict","historical","wide_hub","nested")
ARMS=("global","compiled","memo","indexed")
CAPS=h.CAPS
REPEATS=3

def fixture(seed,kind):
    if kind not in ("wide_hub","nested"):return h.fixture(seed,kind)
    rng=Random(seed*191+sum(map(ord,kind)));n=7
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)];ds=[[tok() for _ in range(4 if i%2==0 else 3)] for i in range(n)]
    rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,"connected_to",mid);add(mid,TERMINAL,x)
    pairs=[(0,i) for i in range(1,n)] if kind=="wide_hub" else [(0,1),(1,2),(2,0),(2,3),(3,4),(4,2),(4,5),(5,6)]
    edges=[]
    for i,j in pairs:
        p="connected_to";edges.append((i,j,p))
        for a,x in enumerate(ds[i]):
            for b,y in enumerate(ds[j]):
                if a==b==0 or rng.random()<.30:add(x,p,y)
    rng.shuffle(rows);rng.shuffle(edges)
    return rows,roots,edges

def vertices(node):
    if node[0]=="leaf":return frozenset(node[1])
    children=node[2] if node[0]=="separator" else node[1]
    return frozenset().union(*(vertices(ch) for ch in children))

def compile_metadata(node,m,meta):
    m.charge("metadata_nodes")
    if node[0]=="leaf":
        for _ in node[1]:m.charge("metadata_vertices")
        vs=frozenset(node[1])
    else:
        children=node[2] if node[0]=="separator" else node[1]
        vs=frozenset().union(*(compile_metadata(ch,m,meta) for ch in children))
        for _ in vs:m.charge("metadata_vertices")
    meta[node]=vs
    return vs

def merge(a,b,m):
    m.charge("join_candidates");merged=dict(a)
    for k,value in b:
        m.charge("join_binding_reads")
        if k in merged and merged[k]!=value:return None
        merged[k]=value
    m.charge("join_emissions");return tuple(sorted(merged.items()))

def memo_execute(node,ds,edges,ix,fixed,m,memo,meta):
    m.charge("procedure_calls");vs=meta[node]
    local=[]
    for v,x in sorted(fixed.items()):
        m.charge("memo_boundary_reads")
        if v in vs:local.append((v,x))
    key=(node,tuple(local));m.charge("memo_lookups")
    if key in memo:
        m.charge("memo_hits");return memo[key]
    m.charge("memo_misses");fixed=dict(local);kind=node[0]
    if kind=="leaf":
        result=h.leaf(node[1],node[2],ds,edges,ix,fixed,m)
    else:
        if kind=="separator":
            v,children=node[1:];values=(fixed[v],) if v in fixed else ds[v]
        else:v=None;children=node[1];values=(None,)
        result=[]
        for x in values:
            m.charge("composition_contexts");bound=fixed if v is None else fixed|{v:x}
            partial=[()]
            for child in children:
                if not partial:break
                rel=memo_execute(child,ds,edges,ix,bound,m,memo,meta);joined=[]
                for a in partial:
                    for b in rel:
                        row=merge(a,b,m)
                        if row is not None:joined.append(row)
                partial=joined
            result.extend(partial)
    m.charge("memo_writes")
    # Charge retained row references; no cross-query admission.
    for _ in result:m.charge("memo_rows")
    memo[key]=result
    return result

def indexed_execute(node,ds,edges,ix,m):
    """Bottom-up local relations; shared separator indexed once per child."""
    m.charge("procedure_calls")
    kind=node[0]
    if kind=="leaf":return h.leaf(node[1],node[2],ds,edges,ix,{},m)
    if kind=="product":
        partial=[()]
        for child in node[1]:
            if not partial:break
            rel=indexed_execute(child,ds,edges,ix,m);joined=[]
            for a in partial:
                for b in rel:
                    row=merge(a,b,m)
                    if row is not None:joined.append(row)
            partial=joined
        return partial
    v,children=node[1:];tables=[];common=None
    for child in children:
        rel=indexed_execute(child,ds,edges,ix,m);by=defaultdict(list)
        for row in rel:
            m.charge("index_rows")
            for k,value in row:
                m.charge("index_binding_reads")
                if k==v:by[value].append(row);break
            else:raise AssertionError("separator missing")
        if common is None:common=set(by)
        else:
            nxt=set()
            for x in common:
                m.charge("index_intersections")
                if x in by:nxt.add(x)
            common=nxt
        tables.append(by)
        if not common:return []
    result=[]
    for x in sorted(common):
        m.charge("composition_contexts");partial=[()]
        for by in tables:
            m.charge("separator_lookups");joined=[]
            for a in partial:
                for b in by[x]:
                    row=merge(a,b,m)
                    if row is not None:joined.append(row)
            partial=joined
        result.extend(partial)
    return result

def solve(parts,edges,ix,mode,slot,cap=None):
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped]
        for p in parts:
            for _ in p:m.charge("input_proofs")
        if mode=="global":node=h.plan(tuple(range(len(ds))),tuple(range(len(edges))),edges,"global",m)
        else:node=slot.get(len(ds),edges,m)
        meta={}
        if mode=="memo":compile_metadata(node,m,meta)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        if mode=="memo":
            memo={};bindings=memo_execute(node,ds,edges,ix,{},m,memo,meta)
            memo_entries=len(memo);memo_rows=sum(map(len,memo.values()))
        elif mode=="indexed":bindings=indexed_execute(node,ds,edges,ix,m);memo_entries=memo_rows=0
        else:bindings=h.execute(node,ds,edges,ix,{},m);memo_entries=memo_rows=0
        out={}
        for a in bindings:
            key=tuple(v for _,v in a)
            assert len(key)==len(ds) and key not in out
            factors=[]
            for i,v in enumerate(key):
                m.charge("witness_reads");factors.append(set(grouped[i][v]))
            for i,j,pred in edges:
                m.charge("witness_reads");ws=ix.get((pred,key[i]),{}).get(key[j]);assert ws
                factors.append(set(ws))
            m.charge("result_emissions");out[key]=tuple(factors)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
            bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values()),retained_memo_entries=memo_entries,retained_memo_rows=memo_rows)
    except Exhausted:return {},False,dict(m.m,work=m.total)

def main():
    totals=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};audit=Counter();records=[];mem={a:[] for a in ARMS}
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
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
                    # Measure separate warm-plan Python allocation peak, not RSS or timing.
                    for a in ARMS:
                        tracemalloc.start()
                        out,ok,_=solve(refs,edges,ix,a,slots[a])
                        _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
                        assert ok and out==truth;mem[a].append(peak)
                    # Budget refusal and evidence mutation: same plan, entirely new query-local tables.
                    for a in ("memo","indexed"):
                        for budget in (16,64,256):
                            out,ok,m=solve(refs,edges,ix,a,slots[a],budget)
                            assert m["work"]<=budget and (out==truth if ok else not out)
                            audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                    eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
                    changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                    ni,_,nr,nt=prepare(changed,roots,edges)
                    audit["snapshot_changes"]+=1;audit["changed_result"]+=nt!=truth
                    for a in ("memo","indexed"):
                        out,ok,m=solve(nr,edges,ni,a,slots[a]);assert ok and out==nt and m["plan_hits"]==1
                        audit["fresh_snapshot_checks"]+=1
                    perm=list(reversed(range(len(edges))))
                    for a in ("memo","indexed"):
                        out,ok,m=solve(refs,[edges[k] for k in perm],ix,a,slots[a])
                        restored={key:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(k)] for k in range(len(edges))) for key,fs in out.items()}
                        assert ok and restored==truth and m["plan_invalidations"]==1
                        audit["topology_checks"]+=1
    summary={a:{k:median([r[a][k] for r in totals]) for k in sorted(set().union(*(set(r[a]) for r in totals)))} for a in ARMS}
    memory={a:dict(median_peak_bytes=median(v),max_peak_bytes=max(v),cases=len(v)) for a,v in mem.items()}
    z=summary["indexed"];b=summary["compiled"];g=summary["global"];q=summary["memo"]
    gate=dict(exact=True,abstention=True,fresh_snapshot=True,topology_invalidation=True,
        memo_reuse=q.get("memo_hits",0)>0,indexed_reuse=z.get("separator_lookups",0)>0,
        work_vs_compiled=z["work"]<=.95*b["work"],work_vs_global=z["work"]<=.95*g["work"],
        latency_vs_compiled=z["ns"]<=.95*b["ns"],latency_vs_global=z["ns"]<=.95*g["ns"],
        memory_bound=memory["indexed"]["max_peak_bytes"]<=2*memory["global"]["max_peak_bytes"],
        stratum_no_regression=all(v["indexed"]["work"]<=1.1*v["global"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        audit=dict(audit),summary=summary,strata=strata,rounds=totals,records=records,memory=memory,
        memory_raw=mem,repeats=REPEATS,gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

