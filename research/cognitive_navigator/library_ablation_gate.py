"""M16.16: separate structural decomposition, acquired schemas and contradiction screening."""
from collections import Counter
from random import Random
from statistics import median
from time import perf_counter_ns
from pathlib import Path
import json
from . import calibrated_solver_dispatch_gate as prior
from . import refined_role_signature_gate as ref
from . import bounded_separator_recognition_gate as prev
from . import exact_composition_transfer_gate as base
from . import multivariable_strategy_gate as oracle
from . import acquired_hierarchical_schema_gate as a
from .compositional_procedures_gate import Meter,Exhausted

SEEDS=tuple(range(1616201,1616205))
KINDS=("g7_typed","g9_star","g7_g7")
ARMS=("global","compiler","empty","refined","screen_global","screen_refined")
REPEATS=3

def fixture(seed,kind,schemas):
    n,edges=base.topology(kind,schemas);rng=Random(seed*197+sum(map(ord,kind)))
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)]
    width=[3 if v<7 else 2 for v in range(n)]
    if kind=="g9_star":width=[3 if v<9 else 2 for v in range(n)]
    ds=[[tok() for _ in range(w)] for w in width];rows=[];slots=[]
    def add(s,p,o):
        r=dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64)))
        rows.append(r);return r
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,base.prev.P,mid);add(mid,base.prev.TERMINAL,x)
    # In g7_g7 plant a locally supported but globally contradictory triangle
    # by changing just one equality edge to a cyclic shift in the negative pair.
    triangle=()
    if kind=="g7_g7":
        triangle=next((i,j,k) for i,(u,v,p) in enumerate(edges) for j,(x,w,q) in enumerate(edges)
                      for k,(y,z,r) in enumerate(edges) if v==x and w==y and z==u and len({u,v,w})==3 and max(u,v,w)<7)
    for k,(i,j,p) in enumerate(edges):
        rr=[]
        for u,x in enumerate(ds[i]):
            if p!=base.prev.P or k in triangle:
                rr.append(add(x,p,ds[j][u%len(ds[j])]))
            else:
                for v,y in enumerate(ds[j]):
                    if u==v==0 or rng.random()<.65:rr.append(add(x,p,y))
        slots.append(rr)
    veto=triangle[-1] if triangle else next(k for k,(i,j,p) in enumerate(edges) if i>=7 and j>=7) if kind=="g7_typed" else len(edges)-1
    removed={r["id"] for r in slots[veto]};negative=[r for r in rows if r["id"] not in removed]
    if triangle:
        i,j,p=edges[veto]
        negative.extend(dict(r,object=ds[j][(u+1)%len(ds[j])],id="neg-"+r["id"]) for u,r in enumerate(slots[veto]))
    perm=list(range(n));rng.shuffle(perm);mp={v:i for i,v in enumerate(perm)}
    roots=[roots[v] for v in perm];edges=[(mp[i],mp[j],p) for i,j,p in edges];rng.shuffle(edges);rng.shuffle(rows);rng.shuffle(negative)
    return rows,negative,roots,edges

def screen(parts,edges,ix,m):
    ds=[]
    for ps in parts:
        d=set()
        for x,path in ps:m.charge("screen_proof_reads");d.add(x)
        m.charge("screen_domain_reads");ds.append(d)
    for i,d in enumerate(ds):
        m.charge("screen_empty_checks")
        if not d:return ("domain",i)
    for k,(i,j,p) in enumerate(edges):
        m.charge("screen_edge_reads");found=False
        for x in sorted(ds[i]):
            m.charge("screen_index_reads")
            targets=ix.get((p,x),{})
            for y in sorted(ds[j]):
                m.charge("screen_pair_checks")
                if targets.get(y):found=True;break
            if found:break
        if not found:return ("edge",k)
    return None

def solve(parts,e,ix,arm,lib,empty,cap=None):
    if arm=="global" or arm=="compiler":return prev.prior.prev.solve(parts,e,ix,arm,lib,cap)
    if arm in ("empty","refined"):return prev.solve(parts,e,ix,"bounded",empty if arm=="empty" else lib,cap)
    t=perf_counter_ns();m=Meter(cap)
    try:
        cert=screen(parts,e,ix,m);m.charge("screen_dispatch")
        if cert:
            m.charge("screen_refusals")
            node=("leaf",tuple(range(len(parts))),tuple(range(len(e))))
            for _ in node[1]+node[2]:m.charge("contract_slots")
            a.validate(node,len(parts),e)
            dt=perf_counter_ns()-t
            return {},True,dict(m.m,work=m.total,ns=dt,plan_work=m.total,plan_ns=dt,bindings=0,factors=0),node,()
    except Exhausted:return {},False,dict(work=m.total),None,()
    dt=perf_counter_ns()-t
    out,ok,z,node,ps=solve(parts,e,ix,arm.removeprefix("screen_"),lib,empty,None if cap is None else cap-m.total)
    if not ok:return {},False,dict(work=z["work"]+m.total),None,()
    z.update(m.m);z["work"]+=m.total;z["plan_work"]+=m.total;z["ns"]+=dt;z["plan_ns"]+=dt
    return out,ok,z,node,ps

def main():
    schemas,sha=base.freeze.library();assert sha==base.FROZEN
    lib=ref.Refined(schemas,True);empty=ref.Refined((),True)
    audit=Counter();records=[];tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k+"_"+label:{arm:Counter() for arm in ARMS} for k in KINDS for label in ("positive","negative")}
    for seed in SEEDS:
        for kind in KINDS:
            positive,negative,roots,e=fixture(seed,kind,schemas)
            for label,rows in (("positive",positive),("negative",negative)):
                ix,adj,refs,truth=prior.prepare(rows,roots,e)
                assert bool(truth)==(label=="positive"),(seed,kind,label)
                cert=screen(refs,e,ix,Meter())
                assert bool(cert)==(label=="negative" and kind!="g7_g7")
                if label=="negative" and not cert:audit["locally_supported_conflicts"]+=1
                packets=[oracle.SharedExplorer(adj,r).advance(2) for r in roots]
                for phase,parts,complete in (("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)):
                    expected=oracle.partial_truth(truth,parts);assert oracle.resolve(parts,e,ix)[0]==expected
                    for rep in range(REPEATS):
                        order=list(ARMS);Random(seed*31+rep+len(phase)+len(label)).shuffle(order)
                        res={};plans={}
                        for arm in order:
                            out,ok,m,node,ps=solve(parts,e,ix,arm,lib,empty)
                            assert ok and out==expected
                            a.validate(node,len(roots),e);assert complete or oracle.status(out,complete)!="unique"
                            res[arm]=m;plans[arm]=(node,ps);tot[rep][arm].update(m)
                        for arm in ("screen_global","screen_refined"):
                            if not res[arm].get("screen_refusals"):
                                assert plans[arm]==plans[arm.removeprefix("screen_")]
                        if rep==0:
                            audit["checkpoints"]+=1;audit["proof_parity"]+=len(ARMS);audit["incomplete"]+=not complete
                            for arm in ARMS:
                                strata[kind+"_"+label][arm].update(res[arm])
                                audit[arm+"_screen_refusals"]+=res[arm].get("screen_refusals",0)
                            records.append(dict(seed=seed,kind=kind,label=label,phase=phase,arms=res,parents={k:v[1] for k,v in plans.items()}))
                            if phase=="full" and label=="positive":
                                for arm in ARMS:audit[arm+"_positive_composed"]+=res[arm].get("gen3_compositions",0)>0
                for arm in ("screen_global","screen_refined"):
                    for cap in (16,64,256,1024,4096):
                        out,ok,m,_,_=solve(refs,e,ix,arm,lib,empty,cap)
                        assert m["work"]<=cap and (out==truth if ok else not out)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
                changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=oracle.CUTOFF)]
                ni,_,nr,nt=prior.prepare(changed,roots,e)
                out,ok,_,_,_=solve(nr,e,ni,"screen_refined",lib,empty);assert ok and out==nt
                audit["updates"]+=1;audit["changed"]+=nt!=truth
                perm=list(reversed(range(len(e))));out,ok,_,_,_=solve(refs,[e[k] for k in perm],ix,"screen_refined",lib,empty)
                restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(e))) for k,fs in out.items()}
                assert ok and restored==truth;audit["reordered"]+=1
                audit["cases"]+=1;audit["positive"]+=bool(truth);audit["bindings"]+=len(truth);audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    positive={arm:sum(v[arm]["work"] for k,v in strata.items() if k.endswith("_positive")) for arm in ARMS}
    z,g,f,em,c=(summary[k] for k in ("screen_refined","global","refined","empty","compiler"))
    gate=dict(exact=True,screen_sound=True,local_conflict_controls=audit["locally_supported_conflicts"]==len(SEEDS),
        budget=True,updates=True,reorder=True,positive_transfer=audit["screen_refined_positive_composed"]==len(SEEDS)*len(KINDS),
        library_work_vs_empty=f["work"]<=.95*em["work"],library_positive_vs_empty=positive["refined"]<=.95*positive["empty"],
        library_positive_vs_compiler=positive["refined"]<=.95*positive["compiler"],
        screen_work_vs_refined=z["work"]<=.95*f["work"],screened_library_vs_global=z["work"]<=.95*summary["screen_global"]["work"],
        latency_vs_screen_global=z["ns"]<=.95*summary["screen_global"]["ns"])
    print(json.dumps(dict(protocol="mcn-m16.16-library-ablation-v1",source_sha256=base.freeze.digest(Path(__file__).read_bytes()),
        library_sha256=sha,seeds=SEEDS,kinds=KINDS,repeats=REPEATS,audit=audit,summary=summary,strata=strata,
        positive_work=positive,records=records,gate=gate,pass_gate=all(gate.values()),provider_calls=0),sort_keys=True))
if __name__=="__main__":main()
