"""M15.6: plan compositions from declarative typed goals, with exact fallback."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json
from . import compositional_procedures_gate as prev
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-goal-composition-v1"
SEEDS=tuple(range(156201,156207))
KINDS=("AB","BA","overlap","odd","unsupported","ambiguous","missing","conflict","historical","foreign")
ARMS=("direct","greedy","learned")
REPEATS=3
CAPS=(8,32,128)
def fixture(seed,kind):
    recipes={"AB":"AB","BA":"BA","overlap":"CCA","odd":"CAB","unsupported":"ABC","ambiguous":"BC",
             "missing":"ACB","conflict":"BCA","historical":"CBA","foreign":"AC"}
    recipe=tuple(recipes[kind]);rng=Random(seed+sum(map(ord,kind)))
    sizes=[rng.choice((2,3,5)) for _ in range(len(recipe)+1)]
    rows,ds=prev.fixture(seed,recipe,sizes,kind)
    goal=tuple(p for k in recipe for p in prev.PRIMITIVES[k])
    bounds={2*i:tuple(d) for i,d in enumerate(ds)}
    if kind in ("overlap","odd","unsupported"):
        # Remove internal boundaries: several contract segmentations are legal.
        bounds={0:bounds[0],len(goal):bounds[len(goal)]}
    if kind=="odd":
        goal=goal[:-1];bounds.pop(len(goal)+1)
    if kind=="unsupported":
        goal=goal[:-1]+("mentions",);bounds.pop(len(goal))
    return rows,goal,bounds

def oracle(rows,goal,bounds):
    active=reference_active(rows,3)
    current={((l,),()) for l in bounds[0]}
    for i,p in enumerate(goal,1):
        current={(nodes+(r["object"],),ids+(r["id"],)) for nodes,ids in current for r in active
                 if r["subject"]==nodes[-1] and r["predicate"]==p and r["object"] not in nodes
                 and (i not in bounds or r["object"] in bounds[i])}
    return current

def options(goal,bounds,i,contracts,m):
    # A contract cannot skip a declared interior boundary.
    yield (None,1)
    for name,seq in sorted(contracts.items()):
        m.charge("contract_reads")
        end=i+len(seq)
        if end<=len(goal) and goal[i:end]==seq and not any(j in bounds for j in range(i+1,end)):
            yield name,len(seq)

def plan(goal,bounds,contracts,learned,mode,m):
    n=len(goal)
    if mode=="direct":
        path=[]
        for _ in goal:m.charge("plan_steps");path.append((None,1))
        return path,1
    if mode=="greedy":
        i=0;path=[]
        while i<n:
            m.charge("plan_steps")
            name,w=min(options(goal,bounds,i,contracts,m),key=lambda x:(-x[1],x[0] or ""))
            path.append((name,w));i+=w
        return path,1
    # Maximize coverage by contracts, then minimize learned isolated work estimate.
    # Estimates use only declared boundary sizes, never future reachable sets or oracle.
    best={n:(0,0,(),1)}
    for i in range(n-1,-1,-1):
        m.charge("plan_steps");candidates=[]
        for name,w in options(goal,bounds,i,contracts,m):
            m.charge("plan_candidates")
            coverage,cost,suffix,count=best[i+w]
            estimate=0
            if name is not None:
                l=len(bounds[i]) if i in bounds else 5
                r=len(bounds[i+w]) if i+w in bounds else 5
                m.charge("estimate_reads")
                estimate=learned.get((name,prev.bucket(l,r)),100000)
            candidates.append((coverage+(w if name else 0),cost+estimate,((name,w),)+suffix,count))
        coverage=max(c[0] for c in candidates)
        eligible=[c for c in candidates if c[0]==coverage]
        chosen=min(eligible,key=lambda c:(c[1],str(c[2])))
        best[i]=(chosen[0],chosen[1],chosen[2],sum(c[3] for c in eligible))
    return list(best[0][2]),best[0][3]

def segment(seq,left,right,ix,direction,m):
    # Exact one-/two-hop relation with explicit boundary membership and simple local paths.
    out,inc,_=ix;rightset=None if right is None else set(right)
    for _ in left:m.charge("domain_reads")
    if right is not None:
        for _ in right:m.charge("domain_reads")
    result=set()
    if direction=="reverse":
        assert right is not None
        ls=set(left);start=right;preds=seq[::-1];idx=inc
    else:start=left;preds=seq;idx=out
    current={((x,),()) for x in start}
    for j,p in enumerate(preds):
        nxt=set()
        for nodes,ids in sorted(current):
            m.charge("lookups")
            for v,eid in idx.get((nodes[-1],p),()):
                m.charge("edge_reads")
                if v in nodes:continue
                if j==len(preds)-1:
                    if direction=="reverse" and v not in ls:continue
                    if direction=="forward" and rightset is not None and v not in rightset:continue
                m.charge("emissions");nxt.add((nodes+(v,),ids+(eid,)))
        current=nxt
    if direction=="reverse":
        for nodes,ids in current:m.charge("reverse_paths");result.add((nodes[::-1],ids[::-1]))
    else:result=current
    return result

def solve(goal,bounds,ix,mode,contracts,rules,estimates,cap=None):
    m=prev.Meter(cap);start=perf_counter_ns();plan_ns=0;selected=[];ways=0
    try:
        selected,ways=plan(goal,bounds,contracts,estimates,mode,m);plan_ns=perf_counter_ns()-start
        plan_work=m.total
        current={((l,),()) for l in bounds[0]};i=0;ambiguous=0
        for name,w in selected:
            if not current:break
            left=set()
            for nodes,_ in current:m.charge("reachable_reads");left.add(nodes[-1])
            left=tuple(sorted(left));right=bounds.get(i+w)
            direction="forward"
            if name is not None and right is not None:
                if mode=="learned":
                    m.charge("rule_reads");direction=rules.get((name,prev.bucket(len(left),len(right))),"forward")
                elif len(right)<len(left):direction="reverse"
            if name is None:m.charge("primitive_fallbacks")
            relation=segment(goal[i:i+w],left,right,ix,direction,m)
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
            if i<len(goal) and len({n[-1] for n,_ in current})>1:ambiguous+=1
        return current,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,
            ns=perf_counter_ns()-start,witnesses=len(current),covered=sum(w for name,w in selected if name),
            segments=len(selected),alternate_plans=int(ways>1),ambiguous=ambiguous),selected
    except prev.Exhausted:
        return set(),False,dict(m.m,work=m.total),selected

def evaluate(rows,goal,bounds,contracts,rules,estimates,seed,rep):
    ref=oracle(rows,goal,bounds);t=perf_counter_ns();ix=prev.index(rows);index_ns=perf_counter_ns()-t
    assert ix[2]=={r["id"] for r in reference_active(rows,3)}
    order=list(ARMS);Random(seed*101+rep).shuffle(order);res={};plans={}
    for mode in order:
        out,complete,m,selected=solve(goal,bounds,ix,mode,contracts,rules,estimates)
        assert complete and out==ref
        pos=0
        for name,w in selected:
            if name:assert contracts[name]==goal[pos:pos+w] and not any(j in bounds for j in range(pos+1,pos+w))
            else:assert w==1
            pos+=w
        assert pos==len(goal)
        res[mode]=m;plans[mode]=selected
    audit=Counter()
    if rep==0:
        for cap in CAPS:
            out,complete,m,_=solve(goal,bounds,ix,"learned",contracts,rules,estimates,cap)
            assert m["work"]<=cap and (out==ref if complete else not out)
            audit["budget_checks"]+=1;audit["incomplete"]+=not complete
        out,complete,m,p=solve(goal,bounds,ix,"learned",{},{},{})
        assert complete and out==ref and all(name is None for name,_ in p)
        audit["empty_library"]+=1
    return res,plans,ref,audit,index_ns

def main():
    path=Path(__file__).with_name("m15_5_frozen_compositional_skill.json")
    raw=path.read_bytes();skill=json.loads(raw);rules=prev.load(skill)
    assert not set(skill["training"])&set(SEEDS)
    contracts={k:tuple(v["predicates"]) for k,v in skill["contracts"].items()}
    estimates={(r["primitive"],r["context"]):min(r["verified_work"].values())//r["episodes"] for r in skill["rules"]}
    totals=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};audit=Counter();records=[];common=0
    for seed in SEEDS:
        for kind in KINDS:
            rows,goal,bounds=fixture(seed,kind)
            for rep in range(REPEATS):
                res,plans,ref,a,idx=evaluate(rows,goal,bounds,contracts,rules,estimates,seed+sum(map(ord,kind)),rep)
                for mode in ARMS:totals[rep][mode].update(res[mode])
                if rep==0:
                    common+=idx;audit.update(a);audit["cases"]+=1;audit["positive"]+=bool(ref);audit["unresolved"]+=not ref
                    audit["ambiguous_endpoints"]+=len({n[-1] for n,_ in ref})>1
                    audit["alternate_plans"]+=res["learned"]["alternate_plans"]
                    audit["different_plan"]+=plans["learned"]!=plans["greedy"]
                    audit["fallback_cases"]+=any(name is None for name,_ in plans["learned"])
                    for mode in ARMS:strata[kind][mode].update(res[mode])
                    records.append(dict(seed=seed,kind=kind,goal=goal,boundary_positions=sorted(bounds),plans=plans,arms=res))
                    if kind in ("missing","conflict","foreign"):assert not ref
                    if ref:
                        _,ids=min(ref);last=next(r for r in rows if r["id"]==ids[-1])
                        changed=rows+[dict(last,id="update-"+str(seed),object="updated-"+str(seed),epoch=3)]
                        _,_,newref,_,_=evaluate(changed,goal,bounds,contracts,rules,estimates,seed,1)
                        assert newref!=ref;audit["updates"]+=1
    summary={a:{k:median([r[a][k] for r in totals]) for k in sorted(set().union(*(set(r[a]) for r in totals)))} for a in ARMS}
    z=summary["learned"];d=summary["direct"];g=summary["greedy"]
    gate=dict(exact=True,abstention=True,updates=True,empty_library=True,
        automatic_composition=z["covered"]>0,alternative_plans=audit["alternate_plans"]>0,
        uncovered_fallback=audit["fallback_cases"]>0,
        work_vs_direct=z["work"]<=.95*d["work"],work_vs_greedy=z["work"]<=.95*g["work"],
        latency_vs_greedy=z["ns"]<=.95*g["ns"],
        stratum_no_regression=all(v["learned"]["work"]<=1.1*v["greedy"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        skill_sha256=sha256(raw).hexdigest(),audit=dict(audit),summary=summary,strata=strata,rounds=totals,
        records=records,repeats=REPEATS,common_index_ns_first_round=common,gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

