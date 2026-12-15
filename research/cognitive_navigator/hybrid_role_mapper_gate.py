"""M16.11: frozen structurally gated exact role mapper, calibrated before held-out."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
from statistics import median
from random import Random
from time import perf_counter_ns
from itertools import permutations
import json,sys
from . import acquired_hierarchical_schema_gate as a
from . import third_generation_schema_gate as prev
from . import indexed_schema_recognition_gate as idx
from . import incremental_role_bijection_gate as inc
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer
from .generic_constraint_graph_gate import resolve,status
from .compositional_procedures_gate import Meter,Exhausted
from .global_conjunctive_budget_gate import CUTOFF

PROTOCOL="mcn-frozen-hybrid-role-mapper-v1"
TRAIN=(1611101,1611102)
TEST=tuple(range(1611201,1611205))
THRESHOLDS=(0,2,3,4,5,6)
KINDS=inc.KINDS
ARMS=("exhaustive","incremental","hybrid")
REPEATS=3

def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()

def library():
    base,sha=idx.library_data()
    raw=Path(__file__).with_name("m16_9_frozen_third_generation.json").read_bytes()
    return prev.load(json.loads(raw),base,sha),digest(raw)

def cycles(lengths):
    es=[];start=0
    for n in lengths:
        es.extend((start+i,start+(i+1)%n,"connected_to") for i in range(n));start+=n
    return tuple(es)

def control_graphs():
    return [cycles(x) for x in ((4,),(2,2),(6,),(3,3),(4,2),(2,2,2))]+[
        ((0,1,"connected_to"),(0,1,"connected_to"),(1,2,"located_at"),(2,2,"connected_to")),
        ((0,1,"connected_to"),(0,1,"located_at"),(1,2,"connected_to"),(2,2,"connected_to"))]

def renamed(es,n,rng):
    perm=list(range(n));rng.shuffle(perm)
    target=[(perm[i],perm[j],p) for i,j,p in es];rng.shuffle(target)
    return target

def mapping(schema,target,fn,cap=None):
    m=Meter(cap);t=perf_counter_ns();n=schema["n"]
    try:
        out=fn(schema,tuple(range(n)),tuple(range(len(target))),target,m)
        return out,True,dict(m.m,work=m.total,ns=perf_counter_ns()-t)
    except Exhausted:return None,False,dict(m.m,work=m.total,ns=perf_counter_ns()-t)

def choose(schema,vs,ks,edges,m,threshold):
    m.charge("dispatch")
    if len(vs)<=threshold:
        m.charge("exhaustive_selected");return a.schema_map(schema,vs,ks,edges,m)
    m.charge("incremental_selected");return inc.incremental(schema,vs,ks,edges,m)

class Hybrid(prev.Indexed):
    def __init__(self,schemas,threshold):
        super().__init__(schemas);self.threshold=threshold
    def match(self,vs,ks,edges,m):
        k=idx.key(vs,ks,edges,m);m.charge("bucket_lookups")
        for s in self.lib.buckets.get(k,()):
            m.charge("schema_reads");m.charge("exact_match_calls")
            node=choose(s,vs,ks,edges,m,self.threshold)
            if node is not None:
                m.charge("schema_hits");m.charge("gen"+str(s["generation"])+"_hits")
                return node,((self.ids[id(s)],s["generation"]),)
            m.charge("collision_rejects")
        return None,()

def calibration(schemas):
    records=[]
    def compare(schema,target,seed,kind):
        e,ok,em=mapping(schema,target,a.schema_map);assert ok
        i,ok,im=mapping(schema,target,inc.incremental);assert ok and e==i
        records.append(dict(seed=seed,kind=kind,n=schema["n"],accepted=e is not None,
                            exhaustive=em,incremental=im))
    for seed in TRAIN:
        rng=Random(seed)
        for s in schemas:
            compare(s,renamed(s["edges"],s["n"],rng),seed,"library_renaming")
        # Same degree signatures with nonisomorphic cycle partitions.
        for left,right in (((4,),(2,2)),((6,),(3,3)),((3,3),(4,2))):
            es=cycles(left);n=sum(left)
            s=dict(n=n,edges=es,plan=("leaf",tuple(range(n)),tuple(range(len(es)))))
            compare(s,renamed(cycles(right),n,rng),seed,"collision")
    costs={str(t):sum(r["exhaustive" if r["n"]<=t else "incremental"]["work"]+2 for r in records) for t in THRESHOLDS}
    threshold=min(THRESHOLDS,key=lambda t:(costs[str(t)],t))
    return threshold,costs,records

def controls(threshold):
    graphs=control_graphs();audit=Counter();tot={arm:Counter() for arm in ARMS};records=[]
    for i,es in enumerate(graphs):
        n=max(max(x,y) for x,y,p in es)+1
        schema=dict(n=n,edges=es,plan=("leaf",tuple(range(n)),tuple(range(len(es)))))
        for j,fs in enumerate(graphs):
            if max(max(x,y) for x,y,p in fs)+1!=n:continue
            rng=Random(1611299+i*17+j)
            target=renamed(fs,n,rng);target_counter=Counter(target)
            truth=any(Counter((p[x],p[y],r) for x,y,r in es)==target_counter for p in permutations(range(n)))
            fns={"exhaustive":a.schema_map,"incremental":inc.incremental,
                 "hybrid":lambda s,v,k,e,m:choose(s,v,k,e,m,threshold)}
            outputs=[];metrics={}
            for arm,fn in fns.items():
                out,ok,m=mapping(schema,target,fn);assert ok and (out is not None)==truth
                if out is not None:a.validate(out,n,target)
                outputs.append(out);tot[arm].update(m);metrics[arm]=m
            assert outputs[0]==outputs[1]==outputs[2]
            audit["pairs"]+=1;audit["accepted"]+=truth;audit["rejected"]+=not truth
            for cap in (4,32,128):
                out,ok,m=mapping(schema,target,fns["hybrid"],cap)
                assert m["work"]<=cap and (out==outputs[0] if ok else out is None)
                audit["budget_checks"]+=1;audit["budget_exhausted"]+=not ok
            records.append(dict(source=i,target=j,accepted=truth,metrics=metrics))
    return dict(audit=dict(audit),summary={k:dict(v) for k,v in tot.items()},records=records)

def test(schemas,threshold):
    libs={"exhaustive":prev.Indexed(schemas),"incremental":inc.Fast(schemas),"hybrid":Hybrid(schemas,threshold)}
    audit=Counter();tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS};records=[]
    for seed in TEST:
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
                    assert plans["exhaustive"]==plans["incremental"]==plans["hybrid"]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for arm in ARMS:strata[kind][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=res))
            audit["cases"]+=1;audit["positive"]+=bool(truth);audit["final_bindings"]+=len(truth)
            audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
            for cap in (16,64,256,1024):
                out,ok,m,_,_=prev.solve(refs,edges,ix,"hybrid",libs["hybrid"],cap)
                assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,edges)
            out,ok,_,_,_=prev.solve(nr,edges,ni,"hybrid",libs["hybrid"]);assert ok and out==nt
            audit["updates"]+=1;audit["changed_result"]+=nt!=truth
            perm=list(reversed(range(len(edges))))
            out,ok,_,_,_=prev.solve(refs,[edges[k] for k in perm],ix,"hybrid",libs["hybrid"])
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(edges))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z=summary["hybrid"];i=summary["incremental"];e=summary["exhaustive"];ctrl=controls(threshold)
    gate=dict(exact=True,identical_plans=True,abstention=True,updates=True,reordered=True,collision_control=True,
        both_methods=z.get("exhaustive_selected",0)>0 and z.get("incremental_selected",0)>0,
        work_vs_exhaustive=z["work"]<=.8*e["work"],latency_vs_exhaustive=z["ns"]<=.9*e["ns"],
        work_vs_incremental=z["work"]<=.95*i["work"],latency_vs_incremental=z["ns"]<=.95*i["ns"],
        stratum_no_regression=all(v["hybrid"]["work"]<=1.1*min(v["incremental"]["work"],v["exhaustive"]["work"]) for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=strata,rounds=tot,records=records,
                control=ctrl,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);schemas,lib_sha=library();source=digest(Path(__file__).read_bytes())
    if phase=="train":
        t,costs,records=calibration(schemas)
        frozen=dict(v=1,protocol=PROTOCOL,source_sha256=source,library_sha256=lib_sha,
                    training=list(TRAIN),threshold=t,candidates=list(THRESHOLDS),costs=costs)
        p.write_bytes(canonical(frozen)+b"\n");r=dict(threshold=t,costs=costs,episodes=len(records),records=records)
    else:
        assert phase=="test";frozen=json.loads(p.read_bytes())
        assert frozen["source_sha256"]==source and frozen["library_sha256"]==lib_sha
        assert frozen["training"]==list(TRAIN) and not set(TRAIN)&set(TEST)
        assert frozen["threshold"] in THRESHOLDS and frozen["threshold"]==min(THRESHOLDS,key=lambda t:(frozen["costs"][str(t)],t))
        r=test(schemas,frozen["threshold"]);r["threshold"]=frozen["threshold"]
    r.update(protocol=PROTOCOL,phase=phase,source_sha256=source,library_sha256=lib_sha,
             policy_sha256=digest(p.read_bytes()),unsafe=0,provider_calls=0)
    print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()

