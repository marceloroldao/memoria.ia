"""M16.18: equal-capacity exact-isomorphism plan caches, fresh evidence."""
from collections import Counter,OrderedDict
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
from itertools import permutations
import json
from . import amortized_plan_reuse_gate as prev
from . import refined_role_signature_gate as ref
from . import acquired_hierarchical_schema_gate as a
from .compositional_procedures_gate import Meter,Exhausted

SEEDS=tuple(range(1618201,1618204))
KINDS=prev.KINDS
ARMS=("global","ordered_empty","ordered_refined","iso_compiler","iso_empty","iso_refined")
REPEATS=3
LIMIT=2
STEPS=(0,1,2,3,4,5,6,7,8,9,10,11)

def snapshot(pos,neg,roots,e,seed,step):
    rows,rs,es=prev.snapshot(pos,neg,roots,e,seed,step)
    # Independent role permutation as well as edge-slot permutation, except
    # anchors 0,3,11. Variant 2 has a genuinely new typed obligation.
    if step not in (0,3,11):
        rng=Random(seed*1789+step);perm=list(range(len(rs)));rng.shuffle(perm)
        mp={v:i for i,v in enumerate(perm)}
        rs=[rs[v] for v in perm];es=[(mp[i],mp[j],p) for i,j,p in es];rng.shuffle(es)
    return rows,rs,tuple(es)

def signature(n,e,m):
    return ref.inc.idx.key(tuple(range(n)),tuple(range(len(e))),e,m)

def lookup(n,e,cache,iso,m):
    m.charge("cache_key")
    for _ in e:m.charge("cache_key_edges")
    key=(n,tuple(e));m.charge("cache_lookup")
    if key in cache:
        m.charge("direct_hits");node,ps,_=cache[key];return key,node,ps,None
    sig=None
    if iso:
        sig=signature(n,e,m)
        for k,(node,ps,s) in cache.items():
            m.charge("cache_candidate_reads")
            if sig!=s:continue
            m.charge("cache_exact_matches")
            schema=dict(n=k[0],edges=k[1],plan=node)
            mapped=ref.mapper(schema,tuple(range(n)),tuple(range(len(e))),e,m,True)
            if mapped is not None:
                m.charge("iso_hits");return k,mapped,ps,sig
            m.charge("cache_collision_rejects")
    m.charge("cache_misses");return key,None,(),sig

def solve(parts,e,ix,arm,lib,empty,cache,cap=None):
    t=perf_counter_ns();m=Meter(cap);cached=arm!="global";iso=arm.startswith("iso_")
    try:
        grouped=[prev.h.groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        node=None;ps=();key=None;sig=None;hit=False
        if cached:
            key,node,ps,sig=lookup(n,e,cache,iso,m);hit=node is not None
        if not hit:
            vs=tuple(range(n));ks=tuple(range(len(e)))
            if arm in ("global","iso_compiler"):
                node=prev.h.plan(vs,ks,e,"global" if arm=="global" else "separator",m)
            else:
                node,ps=prev.prior.prev.bounded(vs,ks,e,lib if arm.endswith("refined") else empty,m)
        def charge(q):
            m.charge("contract_nodes")
            if q[0]=="leaf":
                for _ in q[1]+q[2]:m.charge("contract_slots")
            else:
                for ch in (q[2] if q[0]=="separator" else q[1]):charge(ch)
        charge(node);a.validate(node,n,e)
        pw=m.total;pn=perf_counter_ns()-t;out={}
        for row in prev.h.execute(node,ds,e,ix,{},m):
            k=tuple(v for _,v in row);assert len(k)==n and k not in out;fs=[]
            for i,v in enumerate(k):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in e:
                m.charge("witness_reads");ws=ix.get((p,k[i]),{}).get(k[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[k]=tuple(fs)
        if cached:
            evict=not hit and len(cache)>=LIMIT
            m.charge("cache_touch" if hit else "cache_admission")
            if evict:m.charge("cache_evictions")
            if evict:cache.popitem(last=False)
            if not hit:cache[key]=(node,ps,sig)
            cache.move_to_end(key);assert len(cache)<=LIMIT
        return out,True,dict(m.m,work=m.total,plan_work=pw,plan_ns=pn,ns=perf_counter_ns()-t,bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node,ps
    except Exhausted:return {},False,dict(work=m.total),None,()

def controls():
    p="connected_to";n=6
    cycle=tuple((i,(i+1)%n,p) for i in range(n))
    triangles=tuple((i,(i//3)*3+(i+1)%3,p) for i in range(n))
    typed=cycle[:-1]+((5,0,"located_at"),)
    audit=Counter();cost=Counter()
    for seed in SEEDS:
        for source in (cycle,triangles,typed):
            node=("leaf",tuple(range(n)),tuple(range(len(source))));m=Meter()
            cache=OrderedDict({(n,source):(node,(),signature(n,source,m))})
            for target in (cycle,triangles,typed):
                rng=Random(seed+len(target));perm=list(range(n));rng.shuffle(perm)
                es=[(perm[i],perm[j],p) for i,j,p in target];rng.shuffle(es);es=tuple(es)
                expected=any(Counter((r[i],r[j],p) for i,j,p in source)==Counter(es) for r in permutations(range(n)))
                m=Meter();_,mapped,_,_=lookup(n,es,cache,True,m)
                assert (mapped is not None)==expected
                if mapped is not None:a.validate(mapped,n,es)
                audit["pairs"]+=1;audit["accepted"]+=expected;audit["rejected"]+=not expected
                audit["collision_rejects"]+=m.m["cache_collision_rejects"];cost.update(m.m);cost["work"]+=m.total
                for cap in (4,32,128):
                    before=list(cache.items());m=Meter(cap)
                    try:
                        _,mapped,_,_=lookup(n,es,cache,True,m);assert (mapped is not None)==expected
                    except Exhausted:audit["incomplete"]+=1
                    assert m.total<=cap and list(cache.items())==before;audit["budget_checks"]+=1
    assert audit["collision_rejects"]>=2*len(SEEDS)
    return dict(audit=dict(audit),work=dict(cost))

def main():
    schemas,sha=prev.prior.base.freeze.library();assert sha==prev.prior.base.FROZEN
    lib=ref.Refined(schemas,True);empty=ref.Refined((),True)
    audit=Counter();records=[];tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS}
    for seed in SEEDS:
        for kind in KINDS:
            pos,neg,roots,e=prev.prior.fixture(seed,kind,schemas)
            caches=[{arm:OrderedDict() for arm in ARMS} for _ in range(REPEATS)];seen=set()
            for step in STEPS:
                rows,rs,es=snapshot(pos,neg,roots,e,seed,step)
                ix,_,parts,truth=prev.prior.prior.prepare(rows,rs,es)
                ids={r["id"] for r in rows};assert not seen&ids;seen.update(ids)
                if prev.SCHEDULE[step]!=2:assert bool(truth)==(step%3!=1)
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+step).shuffle(order);res={};parents={}
                    for arm in order:
                        out,ok,z,node,ps=solve(parts,es,ix,arm,lib,empty,caches[rep][arm]);assert ok and out==truth
                        assert all(w in ids for fs in out.values() for factor in fs[len(rs):] for w in factor)
                        res[arm]=z;parents[arm]=ps;tot[rep][arm].update(z)
                    for metric in ("direct_hits","iso_hits","cache_misses","cache_evictions"):
                        assert len({res[arm].get(metric,0) for arm in ("iso_compiler","iso_empty","iso_refined")})==1
                        assert res["ordered_empty"].get(metric,0)==res["ordered_refined"].get(metric,0)
                    if rep==0:
                        audit["proof_parity"]+=len(ARMS);audit["positive"]+=bool(truth)
                        audit["bindings"]+=len(truth);audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                        audit["positive_iso_reuse"]+=bool(truth) and bool(res["iso_refined"].get("iso_hits")) and any(g==3 for _,g in parents["iso_refined"])
                        for arm in ARMS:
                            strata[kind][arm].update(res[arm])
                            for k in ("direct_hits","iso_hits","cache_misses","cache_evictions"):audit[arm+"_"+k]+=res[arm].get(k,0)
                        records.append(dict(seed=seed,kind=kind,step=step,variant=prev.SCHEDULE[step],arms=res,parents=parents))
                for arm in ("iso_compiler","iso_empty","iso_refined"):
                    for cap in (16,128,1024):
                        c=caches[0][arm].copy();before=list(c.items())
                        out,ok,z,_,_=solve(parts,es,ix,arm,lib,empty,c,cap)
                        assert z["work"]<=cap and (out==truth if ok else not out and list(c.items())==before)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                audit["snapshots"]+=1
            audit["sessions"]+=1
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z,c,e,o,g=(summary[k] for k in ("iso_refined","iso_compiler","iso_empty","ordered_refined","global"));ctrl=controls()
    gate=dict(exact=True,equal_cache=True,collision_controls=True,fresh_evidence=True,budget=True,
        cross_layout_positive=audit["positive_iso_reuse"]>0,
        hit_gain=z.get("direct_hits",0)+z.get("iso_hits",0)>o.get("direct_hits",0),
        work_vs_ordered=z["work"]<=.95*o["work"],latency_vs_ordered=z["ns"]<=.95*o["ns"],
        work_vs_compiler=z["work"]<=.95*c["work"],work_vs_empty=z["work"]<=.95*e["work"],
        work_vs_global=z["work"]<=.95*g["work"],
        strata=all(v["iso_refined"]["work"]<=1.1*v["iso_empty"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol="mcn-m16.18-isomorphic-plan-reuse-v1",source_sha256=prev.prior.base.freeze.digest(Path(__file__).read_bytes()),
        library_sha256=sha,seeds=SEEDS,kinds=KINDS,schedule=prev.SCHEDULE,capacity=LIMIT,repeats=REPEATS,audit=audit,
        summary=summary,strata=strata,control=ctrl,records=records,gate=gate,pass_gate=all(gate.values()),provider_calls=0),sort_keys=True))
if __name__=="__main__":main()
