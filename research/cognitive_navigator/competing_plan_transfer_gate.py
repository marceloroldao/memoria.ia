"""M15.7 — frozen empirical plan choice among competing exact chain tilings."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json,sys
from . import goal_composition_gate as prev
from . import compositional_procedures_gate as prim
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-competing-plan-transfer-v1"
TRAIN=tuple(range(157101,157109))
TEST=tuple(range(157201,157209))
LENGTHS=(3,5,7)
REGIMES=("early_fan","late_fan","middle_fan")
ARMS=("direct","greedy","learned")
REPEATS=3
CAPS=(8,32,128)
P="connected_to"

def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()

def fixture(seed,n,regime,kind="normal"):
    rng=Random(seed*137+n*19+sum(map(ord,regime+kind)))
    # Endpoint cardinalities and internal widths vary; graph IDs contain no regime label.
    sizes=[2+rng.randrange(2)]+[3+rng.randrange(3) for _ in range(n-1)]+[2+rng.randrange(2)]
    if regime=="early_fan":sizes[1]=9+rng.randrange(3)
    elif regime=="late_fan":sizes[-2]=9+rng.randrange(3)
    elif regime=="middle_fan":sizes[n//2]=9+rng.randrange(3)
    elif regime=="shift":sizes[1]=9+rng.randrange(3);sizes[-2]=9+rng.randrange(3)
    else:raise ValueError(regime)
    layers=[tuple("n"+str(rng.getrandbits(96)) for _ in range(w)) for w in sizes]
    rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id="e"+str(rng.getrandbits(96))))
    goal=[P]*n
    if kind in ("conflict","historical"):goal[-1]="located_at"
    elif kind=="unsupported":goal[n//2]="mentions"
    for i,p in enumerate(goal):
        left,right=layers[i:i+2]
        for j,l in enumerate(left):
            # Guaranteed path across first nodes, independently randomized alternatives.
            k=1 if p!="connected_to" else min(len(right),1+rng.randrange(2+(3 if len(right)>=9 else 0)))
            choices=set(rng.sample(right,k))
            if j==0:choices.add(right[0])
            if p!="connected_to":choices={right[0] if j==0 else rng.choice(right)}
            for r in sorted(choices):
                if i==n-1 and kind=="missing":continue
                add(l,p,r,ns="other" if i==n-1 and kind=="foreign" else "main")
            if i==n-1 and kind=="conflict":add(l,p,"outside"+str(j))
            if i==n-1 and kind=="historical":add(l,p,"old"+str(j),0);add(l,p,"future"+str(j),4)
            if i==n-1 and kind=="cycle":add(l,p,layers[0][0])
    if kind=="cycle":
        add(layers[1][0],P,layers[0][0])
        add(layers[0][0],P,layers[1][0]) # duplicate evidence retained
    rng.shuffle(rows)
    return rows,tuple(goal),{0:layers[0],n:layers[-1]}

def context(goal,bounds,ix,m):
    # Observable endpoint edge degrees, charged; never query interior solution sets.
    out,inc,_=ix
    left,right=bounds[0],bounds[len(goal)]
    l=r=0
    for v in left:m.charge("context_lookup");l+=len(out.get((v,goal[0]),()))
    for v in right:m.charge("context_lookup");r+=len(inc.get((v,goal[-1]),()))
    # Compare average degrees using integer arithmetic. Saturated category handles sparse ends.
    a,b=l*len(right),r*len(left)
    shape="left_dense" if a>2*b else "right_dense" if b>2*a else "balanced"
    return (len(goal),shape)

def tilings(goal,contracts):
    # Fixed finite grammar, all maximal-coverage segmentations.
    def visit(i):
        if i==len(goal):return [((),0)]
        ans=[]
        for name,seq in [(None,(goal[i],))]+list(sorted(contracts.items())):
            w=len(seq)
            if goal[i:i+w]!=seq:continue
            for rest,c in visit(i+w):ans.append((((name,w),)+rest,c+(w if name else 0)))
        return ans
    candidates=visit(0);best=max(c for _,c in candidates)
    return sorted((p for p,c in candidates if c==best),key=lambda p:tuple((-w,name or "") for name,w in p))

def execute(goal,bounds,ix,plan,m,rules):
    current={((l,),()) for l in bounds[0]};i=0
    for name,w in plan:
        if not current:break
        left=set()
        for nodes,_ in current:m.charge("reachable_reads");left.add(nodes[-1])
        left=tuple(sorted(left));right=bounds.get(i+w)
        direction="forward"
        if right is not None:
            if name:
                m.charge("direction_rules");direction=rules.get((name,prim.bucket(len(left),len(right))),"forward")
            elif len(right)<len(left):direction="reverse"
        relation=prev.segment(goal[i:i+w],left,right,ix,direction,m)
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
    return current

def library():
    raw=Path(__file__).with_name("m15_5_frozen_compositional_skill.json").read_bytes()
    s=json.loads(raw);return prim.load(s),{k:tuple(v["predicates"]) for k,v in s["contracts"].items()},digest(raw)

def train(rules,contracts):
    totals=defaultdict(Counter);episodes=Counter();audit=Counter();rowslog=[]
    for seed in TRAIN:
        for n in LENGTHS:
            for reg in REGIMES:
                rows,goal,bounds=fixture(seed,n,reg);ix=prim.index(rows);ref=prev.oracle(rows,goal,bounds)
                m=prim.Meter();key=context(goal,bounds,ix,m)
                plans=tilings(goal,contracts);assert len(plans)>1 and ref
                costs=[]
                for p in plans:
                    q=prim.Meter();out=execute(goal,bounds,ix,p,q,rules);assert out==ref
                    costs.append(q.total)
                    single=next(i for i,(name,w) in enumerate(p) if name is None)
                    totals[key][single]+=q.total
                    audit["verified_plans"]+=1
                episodes[key]+=1;audit["episodes"]+=1
                audit["different_costs"]+=len(set(costs))>1
                audit["greedy_not_best"]+=costs[0]>min(costs)
                rowslog.append(dict(seed=seed,length=n,regime=reg,context=key,costs=costs))
    acquired=[]
    for (n,shape),costs in sorted(totals.items()):
        winner=min(costs,key=lambda k:(costs[k],-k))
        acquired.append(dict(length=n,context=shape,single_position=winner,episodes=episodes[n,shape],costs=dict(costs)))
    return dict(v=1,train_seeds=list(TRAIN),rules=acquired,
                precondition="odd chain of connected_to only, endpoint domains only",
                procedure="choose singleton segment position by observed average endpoint degree category",
                postcondition="exact full simple witnessed path set, exhaustive fallback"),dict(audit),rowslog

def greedy(goal,contracts,m):
    i=0;ans=[]
    while i<len(goal):
        m.charge("plan_steps")
        selected=None
        for name,seq in sorted(contracts.items()):
            m.charge("contract_reads")
            if goal[i:i+len(seq)]==seq:selected=(name,len(seq));break
        if selected is None:selected=(None,1)
        ans.append(selected);i+=selected[1]
    return tuple(ans)

def choose(goal,bounds,ix,mode,contracts,learned,m):
    if mode=="direct":
        m.charge("plan_steps");return ((None,len(goal)),),False
    if mode=="learned" and len(goal) in LENGTHS and all(p==P for p in goal) and "C" in contracts and contracts["C"]==(P,P):
        for _ in goal:m.charge("precondition_reads")
        key=context(goal,bounds,ix,m);m.charge("rule_reads")
        if key in learned:
            slot=learned[key];p=[]
            for i in range((len(goal)+1)//2):
                m.charge("plan_steps");p.append((None,1) if i==slot else ("C",2))
            assert sum(w for _,w in p)==len(goal)
            return tuple(p),True
    return greedy(goal,contracts,m),False

def solve(goal,bounds,ix,mode,rules,contracts,learned,cap=None):
    m=prim.Meter(cap);t=perf_counter_ns()
    try:
        p,used=choose(goal,bounds,ix,mode,contracts,learned,m)
        plan_ns=perf_counter_ns()-t;plan_work=m.total
        if mode=="direct":
            # Optimized direct exact traversal, not one-edge joins.
            out=prev.segment(goal,bounds[0],bounds[len(goal)],ix,"forward",m)
        else:out=execute(goal,bounds,ix,p,m,rules)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
             witnesses=len(out),used_rule=int(used)),p
    except prim.Exhausted:return set(),False,dict(work=m.total),()

def test(skill,rules,contracts):
    learned={(r["length"],r["context"]):r["single_position"] for r in skill["rules"]}
    assert not set(skill["train_seeds"])&set(TEST)
    audit=Counter();tot=[{a:Counter() for a in ARMS} for _ in range(REPEATS)];strata=defaultdict(lambda:{a:Counter() for a in ARMS});records=[]
    specs=[(seed,n,reg,"normal") for seed in TEST for n in LENGTHS for reg in REGIMES]
    specs += [(seed,5,"shift",kind) for seed in TEST for kind in ("normal","missing","foreign","conflict","historical","unsupported","cycle")]
    for seed,n,reg,kind in specs:
        rows,goal,bounds=fixture(seed,n,reg,kind);ix=prim.index(rows);ref=prev.oracle(rows,goal,bounds)
        assert ix[2]=={r["id"] for r in reference_active(rows,3)}
        for rep in range(REPEATS):
            order=list(ARMS);Random(seed*101+n+rep+sum(map(ord,reg+kind))).shuffle(order);res={};plans={}
            for arm in order:
                out,complete,m,p=solve(goal,bounds,ix,arm,rules,contracts,learned);assert complete and out==ref
                res[arm]=m;plans[arm]=p;tot[rep][arm].update(m)
            if rep==0:
                audit["cases"]+=1;audit["positive"]+=bool(ref);audit["unresolved"]+=not ref
                audit["different_plan"]+=plans["learned"]!=plans["greedy"]
                audit["used_rule"]+=res["learned"]["used_rule"]
                audit["learned_cheaper"]+=res["learned"]["work"]<res["greedy"]["work"]
                audit["learned_costlier"]+=res["learned"]["work"]>res["greedy"]["work"]
                for arm in ARMS:strata[reg+":"+kind][arm].update(res[arm])
                records.append(dict(seed=seed,length=n,regime=reg,kind=kind,plans=plans,arms=res))
                for cap in CAPS:
                    out,ok,m,_=solve(goal,bounds,ix,"learned",rules,contracts,learned,cap)
                    assert m["work"]<=cap and (out==ref if ok else not out)
                    audit["budget_checks"]+=1;audit["incomplete"]+=not ok
                out,ok,_,_=solve(goal,bounds,ix,"learned",{}, {},{});assert ok and out==ref
                audit["empty_library"]+=1
                if kind in ("missing","foreign","conflict"):assert not ref
                if ref:
                    _,ids=min(ref);last=next(r for r in rows if r["id"]==ids[-1])
                    changed=rows+[dict(last,id="update-"+str(seed),object="updated-"+str(seed),epoch=3)]
                    newref=prev.oracle(changed,goal,bounds);assert newref!=ref
                    out,ok,_,_=solve(goal,bounds,prim.index(changed),"learned",rules,contracts,learned)
                    assert ok and out==newref;audit["updates"]+=1
    summary={a:{k:median([r[a][k] for r in tot]) for k in sorted(set().union(*(set(r[a]) for r in tot)))} for a in ARMS}
    z=summary["learned"];g=summary["greedy"];d=summary["direct"]
    gate=dict(exact=True,abstention=True,updates=True,empty_library=True,competing_plans=audit["different_plan"]>0,
              learned_cheaper_cases=audit["learned_cheaper"]>0,
              work_vs_greedy=z["work"]<=.95*g["work"],latency_vs_greedy=z["ns"]<=.95*g["ns"],
              work_vs_direct=z["work"]<=.95*d["work"],
              stratum_no_regression=all(v["learned"]["work"]<=1.1*v["greedy"]["work"] for v in strata.values()))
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

