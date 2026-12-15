"""M16.14: cached typed signatures and one-round neighbor refinement."""
from collections import Counter,defaultdict
from pathlib import Path
from random import Random
from statistics import median
from itertools import permutations
from time import perf_counter_ns
import json
from . import bounded_separator_recognition_gate as prior
from . import incremental_role_bijection_gate as inc
from . import hybrid_role_mapper_gate as hybrid
from . import acquired_hierarchical_schema_gate as a
from .compositional_procedures_gate import Meter,Exhausted

SEEDS=tuple(range(1614201,1614207))
ARMS=("global","bounded","cached","refined")
REPEATS=3

def colors(vs,es,m,refine):
    adj={v:[] for v in vs}
    for i,j,p in es:
        m.charge("color_edges");adj[i].append(("out",p,j));adj[j].append(("in",p,i))
    c={}
    for v in vs:
        m.charge("color_roles");c[v]=tuple(sorted((d,p) for d,p,_ in adj[v]))
    if not refine:return c
    result={}
    for v in vs:
        m.charge("refinement_roles")
        ns=[]
        for d,p,w in adj[v]:
            m.charge("refinement_neighbors");ns.append((d,p,c[w]))
        result[v]=(c[v],tuple(sorted(ns)))
    return result

def mapper(schema,vertices,ks,edges,m,refine):
    old=tuple(tuple(e) for e in schema["edges"]);n=len(vertices)
    local=[edges[k] for k in ks]
    m.charge("shape_checks")
    if n!=schema["n"] or len(old)!=len(local):return None
    sc=colors(range(n),old,m,refine);tc=colors(vertices,local,m,refine)
    for _ in range(2*n):m.charge("color_histogram_roles")
    if Counter(sc.values())!=Counter(tc.values()):
        m.charge("color_rejects");return None
    buckets=defaultdict(list)
    for u in vertices:m.charge("candidate_bucket_writes");buckets[tc[u]].append(u)
    choices=[]
    for v in range(n):m.charge("candidate_bucket_reads");choices.append(buckets[sc[v]])
    source=defaultdict(Counter);target=defaultdict(Counter);slots_by_edge=defaultdict(list)
    for i,j,p in old:m.charge("source_pair_reads");source[i,j][p]+=1
    for k in ks:
        m.charge("edge_slot_reads");i,j,p=edges[k];target[i,j][p]+=1;slots_by_edge[i,j,p].append(k)
    empty=Counter();assignment=[];used=set()
    def equal(i,j,u,v):
        m.charge("pair_checks");return source.get((i,j),empty)==target.get((u,v),empty)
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
                used.add(u);assignment.append(u);r=visit(v+1);assignment.pop();used.remove(u)
                if r is not None:return r
                continue
            m.charge("adjacency_rejects")
        return None
    mapping=visit(0)
    if mapping is None:return None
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

class Refined(inc.Fast):
    def __init__(self,schemas,refine):
        super().__init__(schemas);self.refine=refine
    def match(self,vs,ks,edges,m):
        k=inc.idx.key(vs,ks,edges,m);m.charge("bucket_lookups")
        for s in self.lib.buckets.get(k,()):
            m.charge("schema_reads");m.charge("exact_match_calls")
            node=mapper(s,vs,ks,edges,m,self.refine)
            if node is not None:
                m.charge("schema_hits");m.charge("gen"+str(s["generation"])+"_hits")
                return node,((self.ids[id(s)],s["generation"]),)
            m.charge("collision_rejects")
        return None,()

def control(schemas):
    # Same coarse signature graphs: preserve directed degrees by target swaps.
    graphs=hybrid.control_graphs();pairs=[]
    for i,es in enumerate(graphs):
        for j,fs in enumerate(graphs):
            n=max(max(x,y) for x,y,p in es)+1
            if max(max(x,y) for x,y,p in fs)+1==n:pairs.append((n,es,fs))
    # Distinguishable non-isomorphic degree-preserving rewirings.
    for seed in range(1614901,1614913):
        rng=Random(seed);n=6
        es=tuple((i,j,"connected_to") for i in range(n) for j in range(n) if i!=j and rng.random()<.33)
        if not es:continue
        for i,(u,v,p) in enumerate(es):
            for j,(x,y,q) in enumerate(es):
                if i<j and u!=x and v!=y and u!=y and x!=v and (u,y,p) not in es and (x,v,q) not in es:
                    fs=list(es);fs[i]=(u,y,p);fs[j]=(x,v,q)
                    if inc.idx.key(tuple(range(n)),tuple(range(len(es))),es,Meter())==inc.idx.key(tuple(range(n)),tuple(range(len(fs))),fs,Meter()):
                        pairs.append((n,es,tuple(fs)))
                    break
            else:continue
            break
    # Exact acceptance with the actual stored procedure trees is covered in main.
    audit=Counter();tot={k:Counter() for k in ARMS[1:]};records=[]
    for i,(n,es,fs) in enumerate(pairs):
        schema=dict(n=n,edges=es,plan=("leaf",tuple(range(n)),tuple(range(len(es)))))
        target=hybrid.renamed(fs,n,Random(1614999+i));tc=Counter(target)
        truth=any(Counter((p[x],p[y],r) for x,y,r in es)==tc for p in permutations(range(n)))
        outputs={};metrics={}
        for arm in ARMS[1:]:
            fn=inc.incremental if arm=="bounded" else lambda s,v,k,e,m:mapper(s,v,k,e,m,arm=="refined")
            out,ok,m=hybrid.mapping(schema,target,fn);assert ok and (out is not None)==truth
            if out is not None:a.validate(out,n,target)
            outputs[arm]=out;metrics[arm]=m;tot[arm].update(m)
        assert outputs["bounded"]==outputs["cached"]==outputs["refined"]
        audit["pairs"]+=1;audit["accepted"]+=truth;audit["rejected"]+=not truth
        for cap in (4,32,128):
            out,ok,m=hybrid.mapping(schema,target,lambda s,v,k,e,m:mapper(s,v,k,e,m,True),cap)
            assert m["work"]<=cap and (out==outputs["bounded"] if ok else out is None)
            audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
        records.append(dict(n=n,source=es,target=target,accepted=truth,arms=metrics))
    return dict(audit=dict(audit),summary={k:dict(v) for k,v in tot.items()},records=records)

def main():
    schemas,sha=prior.prior.freeze.library();assert sha==prior.prior.FROZEN
    libs={"global":inc.Fast(schemas),"bounded":inc.Fast(schemas),"cached":Refined(schemas,False),"refined":Refined(schemas,True)}
    def solve(parts,e,ix,arm,cap=None):return prior.solve(parts,e,ix,"global" if arm=="global" else "bounded",libs[arm],cap)
    audit=Counter();tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in prior.prior.KINDS};records=[]
    for seed in SEEDS:
        for kind in prior.prior.KINDS:
            rows,roots,e=prior.prior.fixture(seed,kind,schemas);ix,adj,refs,truth=prior.prepare(rows,roots,e)
            packets=[prior.SharedExplorer(adj,r).advance(2) for r in roots]
            for phase,parts,complete in (("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)):
                expected=prior.partial_truth(truth,parts);assert prior.resolve(parts,e,ix)[0]==expected
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+len(phase)).shuffle(order);res={};plans={}
                    for arm in order:
                        out,ok,m,node,ps=solve(parts,e,ix,arm);assert ok and out==expected
                        a.validate(node,len(roots),e);assert complete or prior.status(out,complete)!="unique"
                        res[arm]=m;plans[arm]=(node,ps);tot[rep][arm].update(m)
                    assert plans["bounded"]==plans["cached"]==plans["refined"]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["proof_parity"]+=len(ARMS);audit["incomplete"]+=not complete
                        for arm in ARMS:strata[kind][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=res,parents=plans["refined"][1]))
                        if phase=="full" and kind in prior.prior.POS:
                            for arm in ARMS[1:]:audit[arm+"_composed"]+=res[arm].get("gen3_compositions",0)>0
            for cap in (16,64,256,1024,4096):
                out,ok,m,_,_=solve(refs,e,ix,"refined",cap);assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=prior.CUTOFF)]
            ni,_,nr,nt=prior.prepare(changed,roots,e)
            out,ok,_,_,_=solve(nr,e,ni,"refined");assert ok and out==nt
            audit["updates"]+=1;audit["changed"]+=nt!=truth
            perm=list(reversed(range(len(e))));out,ok,_,_,_=solve(refs,[e[k] for k in perm],ix,"refined")
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(e))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
            audit["cases"]+=1;audit["bindings"]+=len(truth);audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    b,c,z,g=(summary[k] for k in ("bounded","cached","refined","global"));ctrl=control(schemas)
    gate=dict(exact=True,identical_plans=True,collision_control=True,safe_budgets=True,updates=True,reorder=True,
        transfer=audit["refined_composed"]==len(SEEDS)*len(prior.prior.POS),work_vs_baseline=z["work"]<=.95*b["work"],
        latency_vs_baseline=z["ns"]<=.95*b["ns"],work_vs_cached=z["work"]<=.95*c["work"],
        mapping_gain=z["mapping_attempts"]<=.8*b["mapping_attempts"],work_vs_global=z["work"]<=.95*g["work"],
        strata=all(v["refined"]["work"]<=1.1*v["bounded"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol="mcn-m16.14-color-refinement-v1",source_sha256=prior.prior.freeze.digest(Path(__file__).read_bytes()),library_sha256=sha,
        seeds=SEEDS,repeats=REPEATS,audit=audit,summary=summary,strata=strata,records=records,control=ctrl,gate=gate,pass_gate=all(gate.values()),provider_calls=0),sort_keys=True))
if __name__=="__main__":main()
