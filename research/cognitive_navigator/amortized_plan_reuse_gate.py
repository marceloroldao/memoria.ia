"""M16.17: equal-capacity topology-plan reuse with fresh evidence."""
from collections import Counter,OrderedDict
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json
from . import library_ablation_gate as prior
from . import hierarchical_decomposition_gate as h
from . import acquired_hierarchical_schema_gate as a
from .compositional_procedures_gate import Meter,Exhausted

SEEDS=tuple(range(1617201,1617204))
KINDS=prior.KINDS
ARMS=("global","compiler_cached","empty_cached","refined_cold","refined_cached")
REPEATS=3
LIMIT=2
SCHEDULE=(0,0,1,0,1,0,2,0,2,1,0,0)

def snapshot(pos,neg,roots,e,seed,step):
    # Keep ordered topology except explicit variants; replace every entity and
    # evidence identifier. Alternate matched positive/negative evidence.
    variant=SCHEDULE[step];rows=neg if step%3==1 else pos
    rng=Random(seed*1009+step);names=sorted({r[k] for r in rows for k in ("subject","object")}|set(roots))
    mp={v:"n"+str(rng.getrandbits(128)) for v in names}
    fresh=[dict(r,subject=mp[r["subject"]],object=mp[r["object"]],id="s"+str(step)+"-"+r["id"]) for r in rows]
    edges=tuple(e) if variant==0 else tuple(reversed(e)) if variant==1 else tuple(e)+((e[0][0],e[0][1],"located_at" if e[0][2]!="located_at" else "belongs_to"),)
    rng.shuffle(fresh)
    return fresh,[mp[r] for r in roots],edges

def solve(parts,edges,ix,arm,lib,empty,cache,cap=None):
    m=Meter(cap);t=perf_counter_ns();cached=arm.endswith("_cached")
    try:
        grouped=[h.groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        key=None;hit=False;parents=()
        if cached:
            m.charge("cache_key")
            for _ in edges:m.charge("cache_key_edges")
            key=(n,tuple(edges));m.charge("cache_lookup")
            hit=key in cache
        if hit:
            m.charge("cache_hits");node,parents=cache[key]
        else:
            if cached:m.charge("cache_misses")
            vs=tuple(range(n));ks=tuple(range(len(edges)))
            if arm in ("global","compiler_cached"):
                node=h.plan(vs,ks,edges,"global" if arm=="global" else "separator",m)
            else:
                node,parents=prior.prev.bounded(vs,ks,edges,empty if arm=="empty_cached" else lib,m)
        # Identical complete structural validation on every execution, even hit.
        def charge(q):
            m.charge("contract_nodes")
            if q[0]=="leaf":
                for _ in q[1]+q[2]:m.charge("contract_slots")
            else:
                for ch in (q[2] if q[0]=="separator" else q[1]):charge(ch)
        charge(node);a.validate(node,n,edges)
        pw=m.total;pn=perf_counter_ns()-t;out={}
        for row in h.execute(node,ds,edges,ix,{},m):
            k=tuple(v for _,v in row);assert len(k)==n and k not in out;fs=[]
            for i,v in enumerate(k):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in edges:
                m.charge("witness_reads");ws=ix.get((p,k[i]),{}).get(k[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[k]=tuple(fs)
        # No cache mutation until all charged work succeeds.
        if cached:
            evict=not hit and len(cache)>=LIMIT
            m.charge("cache_touch" if hit else "cache_admission")
            if evict:m.charge("cache_evictions")
            if evict:cache.popitem(last=False)
            cache[key]=(node,parents);cache.move_to_end(key)
            assert len(cache)<=LIMIT
        return out,True,dict(m.m,work=m.total,plan_work=pw,plan_ns=pn,ns=perf_counter_ns()-t,bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node,parents
    except Exhausted:return {},False,dict(work=m.total),None,()

def main():
    schemas,sha=prior.base.freeze.library();assert sha==prior.base.FROZEN
    lib=prior.ref.Refined(schemas,True);empty=prior.ref.Refined((),True)
    audit=Counter();records=[];tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS};by_step=[{arm:Counter() for arm in ARMS} for _ in SCHEDULE]
    for seed in SEEDS:
        for kind in KINDS:
            pos,neg,roots,e=prior.fixture(seed,kind,schemas)
            caches=[{arm:OrderedDict() for arm in ARMS} for _ in range(REPEATS)]
            seen=set()
            for step in range(len(SCHEDULE)):
                rows,rs,es=snapshot(pos,neg,roots,e,seed,step)
                ix,adj,parts,truth=prior.prior.prepare(rows,rs,es)
                ids={r["id"] for r in rows};assert not ids&seen;seen.update(ids)
                if SCHEDULE[step]!=2:assert bool(truth)==(step%3!=1)
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+step).shuffle(order);res={};plans={}
                    for arm in order:
                        out,ok,z,node,ps=solve(parts,es,ix,arm,lib,empty,caches[rep][arm])
                        assert ok and out==truth
                        assert all(w in ids for fs in out.values() for factor in fs[len(rs):] for w in factor)
                        res[arm]=z;plans[arm]=(node,ps);tot[rep][arm].update(z)
                    assert plans["refined_cached"]==plans["refined_cold"]
                    assert res["compiler_cached"].get("cache_hits",0)==res["empty_cached"].get("cache_hits",0)==res["refined_cached"].get("cache_hits",0)
                    if rep==0:
                        audit["proof_parity"]+=len(ARMS);audit["plan_parity"]+=1
                        audit["hits"]+=res["refined_cached"].get("cache_hits",0);audit["misses"]+=res["refined_cached"].get("cache_misses",0)
                        audit["evictions"]+=res["refined_cached"].get("cache_evictions",0)
                        audit["positive_reuse"]+=bool(truth) and bool(res["refined_cached"].get("cache_hits")) and any(g==3 for _,g in plans["refined_cached"][1])
                        audit["positive"]+=bool(truth);audit["bindings"]+=len(truth);audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                        audit["changed_topology"]+=SCHEDULE[step]!=0
                        for arm in ARMS:strata[kind][arm].update(res[arm]);by_step[step][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,step=step,variant=SCHEDULE[step],arms=res,parents=plans["refined_cached"][1]))
                # Test caps without affecting timed caches; failed work must not admit or reorder plans.
                for arm in ("compiler_cached","empty_cached","refined_cached"):
                    for cap in (16,128,1024):
                        c=caches[0][arm].copy();before=list(c.items())
                        out,ok,z,_,_=solve(parts,es,ix,arm,lib,empty,c,cap)
                        assert z["work"]<=cap and (out==truth if ok else not out and list(c.items())==before)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                audit["snapshots"]+=1
            audit["sessions"]+=1
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z,c,e,f,g=(summary[k] for k in ("refined_cached","compiler_cached","empty_cached","refined_cold","global"))
    gate=dict(exact=True,plan_parity=True,equal_cache=True,positive_reuse=audit["positive_reuse"]>0,eviction=audit["evictions"]>0,
        budget=True,fresh_evidence=True,work_vs_cold=z["work"]<=.95*f["work"],latency_vs_cold=z["ns"]<=.95*f["ns"],
        work_vs_compiler=z["work"]<=.95*c["work"],work_vs_empty=z["work"]<=.95*e["work"],work_vs_global=z["work"]<=.95*g["work"],
        strata=all(v["refined_cached"]["work"]<=1.1*v["empty_cached"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol="mcn-m16.17-plan-reuse-v1",source_sha256=prior.base.freeze.digest(Path(__file__).read_bytes()),
        library_sha256=sha,seeds=SEEDS,kinds=KINDS,schedule=SCHEDULE,capacity=LIMIT,repeats=REPEATS,audit=audit,summary=summary,
        strata=strata,by_step=by_step,records=records,gate=gate,pass_gate=all(gate.values()),provider_calls=0),sort_keys=True))
if __name__=="__main__":main()
