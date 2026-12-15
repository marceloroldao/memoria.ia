"""M15.8: learn direct vs contract composition for conjunctive route goals.
Shared endpoint variable, independent typed paths, exact factorized witnesses.
"""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json,sys
from . import goal_composition_gate as prev
from . import compositional_procedures_gate as prim
from .typed_endpoint_discovery_gate import reference_active,SINGLE

PROTOCOL="mcn-conjunctive-strategy-transfer-v1"
TRAIN=tuple(range(158101,158111))
TEST=tuple(range(158201,158209))
REGIMES=("dense","selective","sparse")
VARIANTS=("shift","disjoint","missing","foreign","conflict","historical","unsupported","duplicate")
ARMS=("direct","compose","learned")
REPEATS=3
CAPS=(16,64,256)
P="connected_to"
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()

def fixture(seed,n,regime):
    rng=Random(seed*173+n*19+sum(map(ord,regime)));rows=[];serial=0
    def tok():
        nonlocal serial
        serial+=1;return "n"+str(rng.getrandbits(80))+"-"+str(serial)
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    endpoints=tuple(tok() for _ in range(8 if regime in ("selective","shift","disjoint","missing","foreign","conflict","historical","unsupported","duplicate") else 4))
    goals=[]
    for i in range(n):
        root=tok()
        seq=(P,P) if (seed+i)%3==0 else (P,P,P,P) if (seed+i)%3==1 else ("belongs_to",P,P)
        if i==n-1 and regime in ("conflict","historical"):seq=seq[:-1]+("located_at",)
        if i==n-1 and regime=="unsupported":seq=seq[:-1]+("mentions",)
        restricted=(regime=="selective" and i==0) or (regime=="shift" and i==n-1)
        thin=restricted or regime=="sparse"
        levels=[(root,)]+[tuple(tok() for _ in range(2 if thin else 6+(seed+i+j)%3)) for j in range(len(seq)-1)]+[endpoints]
        for j,p in enumerate(seq):
            left,right=levels[j:j+2]
            for k,l in enumerate(left):
                final=j==len(seq)-1
                pool=right
                if final and restricted:pool=endpoints[:1]
                if final and regime=="disjoint":pool=endpoints[:2] if i==0 else endpoints[2:4]
                if final and regime=="missing" and i==n-1:continue
                if p in SINGLE or p=="mentions":choices={pool[0] if k==0 else rng.choice(pool)}
                else:
                    width=1 if thin else min(len(pool),3+rng.randrange(3))
                    choices=set(rng.sample(pool,min(width,len(pool))))
                    if k==0:choices.add(pool[0])
                for r in sorted(choices):
                    add(l,p,r,ns="other" if final and regime=="foreign" and i==n-1 else "main")
                    if final and regime=="duplicate" and k==0 and r==pool[0]:add(l,p,r)
                if final and i==n-1 and regime=="conflict":add(l,p,tok())
                if final and i==n-1 and regime=="historical":add(l,p,tok(),0);add(l,p,tok(),4)
        goals.append((root,seq))
    rng.shuffle(rows)
    return rows,tuple(goals),endpoints

def oracle(rows,goals,endpoints):
    # Independent active-row traversal; no contract engine or production indexes.
    active=reference_active(rows,3);parts=[];allowed=set(endpoints)
    for root,seq in goals:
        current={((root,),())}
        for p in seq:
            current={(nodes+(r["object"],),ids+(r["id"],)) for nodes,ids in current for r in active
                     if r["subject"]==nodes[-1] and r["predicate"]==p and r["object"] not in nodes}
        by=defaultdict(set)
        for nodes,ids in current:
            if nodes[-1] in allowed:by[nodes[-1]].add(ids)
        parts.append(by)
    common=set.intersection(*(set(x) for x in parts))
    return {e:tuple(frozenset(x[e]) for x in parts) for e in common}

def library():
    raw=Path(__file__).with_name("m15_5_frozen_compositional_skill.json").read_bytes()
    s=json.loads(raw)
    return prim.load(s),{k:tuple(v["predicates"]) for k,v in s["contracts"].items()},digest(raw)

def context(goals,endpoints,ix,m):
    # Only input goal structure and observable first-edge degrees.
    deg=[]
    for root,seq in goals:
        m.charge("context_lookup")
        deg.append(len(ix[0].get((root,seq[0]),())))
    # Use endpoint domain and aggregate first-edge fanout. No results or interior traversal.
    return (len(goals),"wide" if len(endpoints)>=6 else "narrow",
            "mixed" if min(deg)<=1 and max(deg)>=3 else "uniform")

def greedy(seq,contracts,m):
    i=0;plan=[]
    while i<len(seq):
        m.charge("plan_steps");selected=None
        for name,p in sorted(contracts.items()):
            m.charge("contract_reads")
            if seq[i:i+len(p)]==p:selected=(name,len(p));break
        if selected is None:m.charge("primitive_fallbacks");selected=(None,1)
        plan.append(selected);i+=selected[1]
    return plan

def branch(root,seq,allowed,ix,mode,rules,contracts,m):
    right=tuple(sorted(allowed))
    if mode=="direct":
        result=prev.segment(seq,(root,),right,ix,"forward",m)
    else:
        plan=greedy(seq,contracts,m)
        current={((root,),())};i=0
        for name,w in plan:
            if not current:break
            left=set()
            for nodes,_ in current:m.charge("reachable_reads");left.add(nodes[-1])
            left=tuple(sorted(left));bound=right if i+w==len(seq) else None
            d="forward"
            if bound is not None and name is not None:
                m.charge("direction_rules");d=rules.get((name,prim.bucket(len(left),len(bound))),"forward")
            elif bound is not None and len(bound)<len(left):d="reverse"
            relation=prev.segment(seq[i:i+w],left,bound,ix,d,m)
            by=defaultdict(list)
            for nodes,ids in sorted(relation):m.charge("join_build");by[nodes[0]].append((nodes,ids))
            nxt=set()
            for nodes,ids in sorted(current):
                m.charge("join_lookups")
                for tail,tids in by.get(nodes[-1],()):
                    m.charge("join_candidates")
                    if all(v not in nodes for v in tail[1:]):
                        m.charge("join_emissions");nxt.add((nodes+tail[1:],ids+tids))
            current=nxt;i+=w
        result=current
    by=defaultdict(set)
    for nodes,ids in result:m.charge("factor_emissions");by[nodes[-1]].add(ids)
    return by

def solve(goals,endpoints,ix,arm,rules,contracts,learned,cap=None):
    m=prim.Meter(cap);t=perf_counter_ns();chosen=arm;used=0
    try:
        if arm=="learned":
            k=context(goals,endpoints,ix,m);m.charge("strategy_reads")
            chosen=learned.get(k,"direct");used=int(k in learned)
            if not contracts:chosen="direct";used=0
        for _ in goals:m.charge("goal_reads")
        order=list(range(len(goals)))
        if chosen=="compose":
            # Anchor on cheapest observed root degree, not on oracle selectivity.
            def rank(i):
                m.charge("anchor_reads");root,seq=goals[i]
                return (len(ix[0].get((root,seq[0]),())),len(seq),i)
            order.sort(key=rank)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        parts={};common=set(endpoints)
        for i in order:
            if chosen=="compose" and not common:break
            root,seq=goals[i]
            # Direct arm enumerates all obligations independently. Composition narrows
            # only after a complete verified-by-construction branch enumeration.
            part=branch(root,seq,common if chosen=="compose" else endpoints,ix,chosen,rules,contracts,m)
            parts[i]=part
            next_common=set()
            for e in common:
                m.charge("intersection_checks")
                if e in part:next_common.add(e)
            common=next_common
        result={}
        for e in sorted(common):
            factors=[]
            for i in range(len(goals)):
                m.charge("factor_reads");factors.append(frozenset(parts[i][e]))
            m.charge("result_emissions");result[e]=tuple(factors)
        return result,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,
            ns=perf_counter_ns()-t,endpoints=len(result),witness_factors=sum(len(f) for fs in result.values() for f in fs),
            chosen_direct=int(chosen=="direct"),chosen_compose=int(chosen=="compose"),used_rule=used)
    except prim.Exhausted:return {},False,dict(work=m.total)

def train(rules,contracts):
    totals=defaultdict(Counter);episodes=Counter();audit=Counter();rec=[]
    for seed in TRAIN:
        for n in (2,4):
            for regime in REGIMES:
                rows,goals,ends=fixture(seed,n,regime);ix=prim.index(rows);ref=oracle(rows,goals,ends)
                m=prim.Meter();key=context(goals,ends,ix,m);cost={}
                for arm in ("direct","compose"):
                    out,ok,stats=solve(goals,ends,ix,arm,rules,contracts,{})
                    assert ok and out==ref;cost[arm]=stats["work"];totals[key][arm]+=stats["work"]
                episodes[key]+=1;audit["episodes"]+=1;audit["verified_plans"]+=2
                audit["compose_cheaper"]+=cost["compose"]<cost["direct"];audit["direct_cheaper"]+=cost["direct"]<cost["compose"]
                rec.append(dict(seed=seed,branches=n,regime=regime,context=key,cost=cost))
    acquired=[]
    for k,c in sorted(totals.items()):
        # Require savings to pay for online context/strategy lookups; ties favor direct.
        extra=episodes[k]*(k[0]+1)
        choice="compose" if c["compose"]+extra<c["direct"] else "direct"
        acquired.append(dict(context=list(k),episodes=episodes[k],costs=dict(c),strategy=choice))
    return dict(v=1,training=list(TRAIN),rules=acquired,
                preconditions="conjunctive typed routes with fixed roots and common declared endpoint domain",
                postcondition="exact factorized evidence for all common endpoints"),dict(audit),rec

def test(skill,rules,contracts):
    assert not set(skill["training"])&set(TEST)
    learned={tuple(r["context"]):r["strategy"] for r in skill["rules"]}
    specs=[(seed,n,reg) for seed in TEST for n in (2,4) for reg in REGIMES]
    specs += [(seed,3 if i%2==0 else 4,reg) for seed in TEST for i,reg in enumerate(VARIANTS)]
    audit=Counter();tot=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata=defaultdict(lambda:{a:Counter() for a in ARMS});records=[]
    for seed,n,reg in specs:
        rows,goals,ends=fixture(seed,n,reg);ix=prim.index(rows);ref=oracle(rows,goals,ends)
        assert ix[2]=={r["id"] for r in reference_active(rows,3)}
        if reg in ("disjoint","missing","foreign","conflict"):assert not ref
        for rep in range(REPEATS):
            order=list(ARMS);Random(seed*101+n+rep+sum(map(ord,reg))).shuffle(order);res={}
            for arm in order:
                out,ok,m=solve(goals,ends,ix,arm,rules,contracts,learned)
                assert ok and out==ref
                res[arm]=m;tot[rep][arm].update(m)
            if rep==0:
                audit["cases"]+=1;audit["positive"]+=bool(ref);audit["unresolved"]+=not ref
                audit["ambiguous"]+=len(ref)>1
                audit["learned_direct"]+=res["learned"]["chosen_direct"];audit["learned_compose"]+=res["learned"]["chosen_compose"]
                audit["used_rule"]+=res["learned"]["used_rule"]
                audit["cheaper_than_direct"]+=res["learned"]["work"]<res["direct"]["work"]
                audit["costlier_than_direct"]+=res["learned"]["work"]>res["direct"]["work"]
                audit["cheaper_than_compose"]+=res["learned"]["work"]<res["compose"]["work"]
                for arm in ARMS:strata[reg][arm].update(res[arm])
                records.append(dict(seed=seed,branches=n,regime=reg,arms=res))
                for cap in CAPS:
                    out,ok,m=solve(goals,ends,ix,"learned",rules,contracts,learned,cap)
                    assert m["work"]<=cap and (out==ref if ok else not out)
                    audit["budget_checks"]+=1;audit["incomplete"]+=not ok
                out,ok,_=solve(goals,ends,ix,"learned",{}, {},learned);assert ok and out==ref
                audit["empty_library"]+=1
                if ref:
                    e=min(ref);eid=sorted(ref[e][0])[0][-1];last=next(r for r in rows if r["id"]==eid)
                    changed=rows+[dict(last,id="update-"+str(seed),object="outside-"+str(seed),epoch=3)]
                    newref=oracle(changed,goals,ends);assert newref!=ref
                    out,ok,_=solve(goals,ends,prim.index(changed),"learned",rules,contracts,learned)
                    assert ok and out==newref;audit["updates"]+=1
    summary={a:{k:median([r[a][k] for r in tot]) for k in sorted(set().union(*(set(r[a]) for r in tot)))} for a in ARMS}
    z=summary["learned"];d=summary["direct"];c=summary["compose"]
    gate=dict(exact=True,abstention=True,updates=True,empty_library=True,
              both_strategies=audit["learned_direct"]>0 and audit["learned_compose"]>0,
              work_vs_direct=z["work"]<=.95*d["work"],work_vs_compose=z["work"]<=.95*c["work"],
              latency_vs_direct=z["ns"]<=.95*d["ns"],latency_vs_compose=z["ns"]<=.95*c["ns"],
              stratum_no_regression=all(v["learned"]["work"]<=1.1*min(v["direct"]["work"],v["compose"]["work"]) for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=dict(strata),rounds=tot,records=records,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=digest(Path(__file__).read_bytes());rules,contracts,lib=library()
    if phase=="train":
        s,a,rec=train(rules,contracts);s.update(source_sha256=source,library_sha256=lib)
        p.write_bytes(canonical(s)+b"\n");result=dict(audit=a,rules=s["rules"],records=rec)
    else:
        assert phase=="test";s=json.loads(p.read_bytes());assert s["source_sha256"]==source and s["library_sha256"]==lib
        result=test(s,rules,contracts)
    result.update(protocol=PROTOCOL,phase=phase,source_sha256=source,skill_sha256=digest(p.read_bytes()),library_sha256=lib,unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

