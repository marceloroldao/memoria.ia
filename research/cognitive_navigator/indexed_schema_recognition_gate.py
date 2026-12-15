"""M16.8: bounded structural recognition, exact isomorphism remains authority."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from random import Random
from statistics import median
from time import perf_counter_ns
from itertools import permutations
import json,tracemalloc
from . import acquired_hierarchical_schema_gate as a
from . import cumulative_composite_schema_gate as prev
from . import hierarchical_decomposition_gate as h
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .compositional_procedures_gate import Meter,Exhausted
from .global_conjunctive_budget_gate import CUTOFF

PROTOCOL="mcn-bounded-indexed-schema-recognition-v1"
SEEDS=tuple(range(168201,168207))
SIZES=(6,64,256,1024)
KINDS=prev.KINDS
REPEATS=3
P="connected_to"

def key(vs,ks,edges,m):
    # Full coarse signature; not a proof of graph isomorphism.
    local=[edges[k] for k in ks]
    for _ in ks:m.charge("signature_edges")
    sig={v:[] for v in vs}
    for i,j,p in local:sig[i].append(("out",p));sig[j].append(("in",p))
    for _ in vs:m.charge("signature_roles")
    return (len(vs),tuple(sorted(p for _,_,p in local)),tuple(sorted(tuple(sorted(x)) for x in sig.values())))

def schema_key(s,m):
    return key(tuple(range(s["n"])),tuple(range(len(s["edges"]))),s["edges"],m)

class Library:
    def __init__(self,limit):
        self.limit=limit;self.items=[];self.buckets=defaultdict(list);self.sizes=set()
    def admit(self,s,m):
        # Structural validation of trusted local records. Capacity is entry
        # count, not a byte or RSS limit. No mutation on rejection/exhaustion.
        try:
            n=s["n"];es=tuple(tuple(e) for e in s["edges"])
            assert 2<=n<=9 and len(es)<=36
            assert all(0<=i<n and 0<=j<n and i!=j and isinstance(p,str) and 0<len(p)<=32 for i,j,p in es)
            a.validate(s["plan"],n,es)
        except (AssertionError,KeyError,TypeError,ValueError):return "invalid"
        m.charge("admission_checks")
        k=schema_key(s,m)
        for old in self.buckets.get(k,()):
            m.charge("admission_candidates")
            if a.schema_map(old,tuple(range(n)),tuple(range(len(es))),es,m) is not None:return "duplicate"
        if len(self.items)>=self.limit:return "full"
        m.charge("admission_writes")
        item=dict(n=n,edges=es,plan=s["plan"],generation=s["generation"])
        self.items.append(item);self.buckets[k].append(item);self.sizes.add(n)
        return "admitted"

def library_data():
    first,sha=prev.first_library()
    raw=Path(__file__).with_name("m16_7_frozen_composite_schemas.json").read_bytes()
    lib=prev.load_second(json.loads(raw),first,sha)
    return lib,sha256(raw).hexdigest()

def make_library(base,size):
    # Artificial, independently contract-validated distractors for scaling.
    # They are not claimed to be learned experiences.
    lib=Library(size);m=Meter();start=perf_counter_ns()
    for s in base:assert lib.admit(s,m)=="admitted"
    rng=Random(168101);attempts=0
    if size>6:
        # Deliberate coarse-signature collision: two directed 3-cycles
        # and a single directed 6-cycle have identical role signatures.
        es=tuple((i,3*(i//3)+(i+1)%3,P) for i in range(6))
        s=dict(n=6,edges=es,plan=h.plan(tuple(range(6)),tuple(range(6)),es,"separator",Meter()),generation=0)
        assert lib.admit(s,m)=="admitted"
    while len(lib.items)<size:
        attempts+=1;assert attempts<100000
        n=rng.choice((3,4,5,6,7,8,9))
        pairs=[(i,j) for i in range(n) for j in range(n) if i!=j]
        rng.shuffle(pairs);es=tuple(sorted((i,j,rng.choice((P,"belongs_to","located_at"))) for i,j in pairs[:rng.randint(n-1,min(len(pairs),n+5))]))
        s=dict(n=n,edges=es,plan=h.plan(tuple(range(n)),tuple(range(len(es))),es,"separator",Meter()),generation=0)
        lib.admit(s,m)
    return lib,dict(work=m.total,ns=perf_counter_ns()-start,attempts=attempts,buckets=len(lib.buckets),max_bucket=max(map(len,lib.buckets.values())))

def recognize(vs,ks,edges,lib,mode,m):
    if mode=="indexed":
        k=key(vs,ks,edges,m);m.charge("bucket_lookups");candidates=lib.buckets.get(k,())
    else:candidates=lib.items
    for s in candidates:
        m.charge("schema_reads")
        if s["n"]!=len(vs):continue
        m.charge("exact_match_calls")
        node=a.schema_map(s,vs,ks,edges,m)
        if node is not None:
            m.charge("schema_hits");return node,s["generation"]
        if mode=="indexed":m.charge("signature_collision_rejects")
    return None,None

def connected(vs,ks,edges,lib,mode,m):
    node,g=recognize(vs,ks,edges,lib,mode,m)
    if node is not None:return node
    adj={v:set() for v in vs}
    for k in ks:
        m.charge("plan_edges");i,j,_=edges[k];adj[i].add(j);adj[j].add(i)
    def components(skip=None):
        todo=set(vs)-{skip};result=[]
        while todo:
            v=min(todo);todo.remove(v);group={v};stack=[v]
            while stack:
                u=stack.pop();m.charge("plan_vertices")
                for w in sorted(adj[u]):
                    m.charge("plan_neighbors")
                    if w in todo:todo.remove(w);group.add(w);stack.append(w)
            result.append(tuple(sorted(group)))
        return result
    def sub(verts):
        s=set(verts);slots=[]
        for k in ks:
            m.charge("plan_partition")
            if edges[k][0] in s and edges[k][1] in s:slots.append(k)
        return connected(verts,tuple(slots),edges,lib,mode,m)
    cs=components()
    if len(cs)>1:return ("product",tuple(sub(v) for v in cs))
    options=[]
    if len(vs)>=3:
        for v in vs:
            m.charge("separator_checks");gs=components(v)
            if len(gs)>1:
                hits=0
                # Same size-set heuristic in both arms; isolate recognition.
                for g in gs:
                    m.charge("size_hint_reads");hits+=len(g)+1 in lib.sizes
                options.append((-hits,max(map(len,gs)),-len(gs),v,gs))
    if options:
        _,_,_,v,gs=min(options);m.charge("separator_splits")
        return ("separator",v,tuple(sub(tuple(sorted(g+(v,)))) for g in gs))
    m.charge("schema_fallbacks");return ("leaf",vs,ks)

def solve(parts,edges,ix,lib,mode,cap=None):
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        node=connected(tuple(range(n)),tuple(range(len(edges))),edges,lib,mode,m)
        def charge(q):
            m.charge("contract_nodes")
            if q[0]=="leaf":
                for _ in q[1]+q[2]:m.charge("contract_slots")
            else:
                for ch in (q[2] if q[0]=="separator" else q[1]):charge(ch)
        charge(node);a.validate(node,n,edges)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        bindings=h.execute(node,ds,edges,ix,{},m);out={}
        for row in bindings:
            k=tuple(v for _,v in row);assert len(k)==n and k not in out;fs=[]
            for i,v in enumerate(k):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in edges:
                m.charge("witness_reads");ws=ix.get((p,k[i]),{}).get(k[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[k]=tuple(fs)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node
    except Exhausted:return {},False,dict(work=m.total),None

def main():
    base,sha=library_data();assert len(base)==6
    cases=[]
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=prev.fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            cases.append((seed,kind,rows,roots,edges,ix,adj,refs,truth))
    results={}
    for size in SIZES:
        lib,build=make_library(base,size)
        # Separate index allocation measurement (references to already existing
        # records; not full library RSS or peak admission memory).
        tracemalloc.start();tmp=defaultdict(list)
        for s in lib.items:tmp[schema_key(s,Meter())].append(s)
        _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        assert dict(tmp)==dict(lib.buckets)
        audit=Counter();tot=[{x:Counter() for x in ("sequential","indexed")} for _ in range(REPEATS)]
        strata=defaultdict(lambda:{x:Counter() for x in ("sequential","indexed")});records=[]
        # Explicit collision, unknown shape and capacity controls.
        if size>6:
            es=tuple((i,(i+1)%6,P) for i in range(6))
            assert schema_key(dict(n=6,edges=es),Meter()) in lib.buckets
            for mode in ("sequential","indexed"):
                m=Meter();node,_=recognize(tuple(range(6)),tuple(range(6)),es,lib,mode,m)
                # Random distractors may theoretically contain this graph;
                # generation is deterministic and this control must be absent.
                assert node is None
                if mode=="indexed":assert m.m["signature_collision_rejects"]>=1
                audit["collision_checks"]+=1
        oldlen=len(lib.items)
        assert lib.admit(base[0],Meter())=="duplicate"
        audit["duplicate_rejected"]+=1
        bad=dict(base[0],plan=("leaf",tuple(range(base[0]["n"])),()))
        assert lib.admit(bad,Meter())=="invalid";audit["invalid_rejected"]+=1
        es=((0,1,"unseen_capacity_predicate"),)
        fresh=dict(n=2,edges=es,plan=("leaf",(0,1),(0,)),generation=0)
        assert lib.admit(fresh,Meter())=="full";audit["capacity_rejected"]+=1
        try:lib.admit(fresh,Meter(1))
        except Exhausted:audit["budget_admission_rejected"]+=1
        else:raise AssertionError("expected budget refusal")
        assert len(lib.items)==oldlen and sum(map(len,lib.buckets.values()))==oldlen
        for seed,kind,rows,roots,edges,ix,adj,refs,truth in cases:
            # Compare full and one incomplete domain state, keeping output contract.
            ex=[SharedExplorer(adj,r) for r in roots]
            packets=[x.advance(4) for x in ex]
            states=[("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)]
            for phase,parts,complete in states:
                expected=partial_truth(truth,parts);assert resolve(parts,edges,ix)[0]==expected
                for rep in range(REPEATS):
                    order=["sequential","indexed"];Random(seed*31+rep+len(phase)).shuffle(order)
                    res={};plans={}
                    for mode in order:
                        out,ok,m,node=solve(parts,edges,ix,lib,mode);assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[mode]=m;plans[mode]=node;tot[rep][mode].update(m)
                    assert plans["sequential"]==plans["indexed"]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for mode in order:strata[kind][mode].update(res[mode])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=res))
            audit["cases"]+=1
            for budget in (16,64,256):
                out,ok,m,_=solve(refs,edges,ix,lib,"indexed",budget)
                assert m["work"]<=budget and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,edges)
            out,ok,_,_=solve(nr,edges,ni,lib,"indexed");assert ok and out==nt;audit["updates"]+=1
        summary={mode:{k:median([r[mode][k] for r in tot]) for k in sorted(set().union(*(set(r[mode]) for r in tot)))} for mode in ("sequential","indexed")}
        results[str(size)]=dict(audit=dict(audit),summary=summary,build=build,index_peak_bytes=peak,strata=dict(strata),rounds=tot,records=records)
    big=results["1024"];small=results["6"]
    s=big["summary"]["sequential"];z=big["summary"]["indexed"]
    gate=dict(exact=True,abstention=True,updates=True,collision_rejected=True,bounded_admission=True,
        large_work=z["work"]<=.8*s["work"],large_latency=z["ns"]<=.9*s["ns"],
        large_candidate_reduction=z["exact_match_calls"]<=.2*s["exact_match_calls"],
        small_no_regression=small["summary"]["indexed"]["work"]<=1.1*small["summary"]["sequential"]["work"],
        stratum_no_regression=all(v["indexed"]["work"]<=1.1*v["sequential"]["work"] for v in big["strata"].values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),library_sha256=sha,
        results=results,gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0,repeats=REPEATS),sort_keys=True))
if __name__=="__main__":main()

