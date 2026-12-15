"""M15.5: acquire and compose exact two-hop relational procedures."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json,sys
from .latest_slot_recovery_gate import core,projection
from .typed_endpoint_discovery_gate import reference_active,SINGLE

PROTOCOL="mcn-compositional-procedures-v1"
PRIMITIVES={"A":("connected_to","located_at"),"B":("belongs_to","connected_to"),"C":("connected_to","connected_to")}
TRAIN=tuple(range(155101,155109))
TEST=tuple(range(155201,155207))
BUCKETS=("left_small","balanced","right_small")
KINDS=("AB","BA","ABC","CAB","BCA","ambiguous","missing","conflict","historical","foreign")
ARMS=("forward","size_heuristic","learned")
REPEATS=3
CAPS=(8,32,128)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()
def bucket(l,r):return "left_small" if 2*l<=r else "right_small" if 2*r<=l else "balanced"

def fixture(seed,recipe,sizes,kind):
    rng=Random(seed*71+sum(map(ord,kind)));rows=[];n=0
    def tok():
        nonlocal n
        n+=1;return "n"+str(rng.getrandbits(64))+"-"+str(n)
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    ds=[tuple(tok() for _ in range(x)) for x in sizes]
    planted=[rng.choice(d) for d in ds]
    for i,name in enumerate(recipe):
        p,q=PRIMITIVES[name];left,right=ds[i:i+2]
        mids=[tok() for _ in range(6+seed%3)]
        # One valid planted route, plus independently sampled alternatives.
        for l in left:
            choices=[mids[0]] if l==planted[i] else [rng.choice(mids)]
            if p not in SINGLE:choices+=rng.sample(mids[1:],rng.randrange(0,min(4,len(mids))))
            for m in sorted(set(choices)):add(l,p,m)
        for j,m in enumerate(mids):
            choices=[planted[i+1]] if j==0 else [rng.choice(right)]
            if q not in SINGLE:choices+=rng.sample(list(right),rng.randrange(0,min(3,len(right))))
            for r in sorted(set(choices)):
                if i==len(recipe)-1 and kind in ("missing","foreign"):
                    if kind=="foreign":add(m,q,r,1,"other")
                else:add(m,q,r)
        # Directional noise costs: unused intermediate and out-of-domain targets/sources.
        # Single-valued slots are never accidentally overwritten.
        for l in left:
            if p not in SINGLE:
                for _ in range(3 if name=="A" else 1):add(l,p,tok())
        for r in right:
            for _ in range(3 if name=="B" else 1):add(tok(),q,r)
        for m in mids:
            add(m,"mentions",tok())
        if i==len(recipe)-1 and kind=="conflict":
            assert q in SINGLE
            for m in mids:add(m,q,tok(),1)
        if i==len(recipe)-1 and kind=="historical":
            assert q in SINGLE
            add(mids[0],q,tok(),0);add(mids[0],q,tok(),4)
        if i==len(recipe)-1 and kind=="ambiguous" and q not in SINGLE:
            add(mids[0],q,next(r for r in right if r!=planted[i+1]))
    rng.shuffle(rows)
    return rows,ds

def index(rows):
    es=projection(core(rows));out=defaultdict(list);inc=defaultdict(list)
    for e in es:
        out[e.subject,e.predicate].append((e.object,e.evidence_id))
        inc[e.object,e.predicate].append((e.subject,e.evidence_id))
    return out,inc,{e.evidence_id for e in es}

class Exhausted(Exception):pass
class Meter:
    def __init__(self,cap=None):self.cap=cap;self.total=0;self.m=Counter()
    def charge(self,k):
        if self.cap is not None and self.total>=self.cap:raise Exhausted()
        self.total+=1;self.m[k]+=1

def primitive(name,left,right,ix,direction,m):
    p,q=PRIMITIVES[name];out,inc,_=ix
    ls,rs=set(left),set(right);result=set()
    # Charge construction of domain membership sets and each index read/edge examined.
    for _ in left+right:m.charge("domain_reads")
    if direction=="forward":
        for l in left:
            m.charge("lookups")
            for mid,e1 in out.get((l,p),()):
                m.charge("edge_reads")
                if mid==l:continue
                m.charge("lookups")
                for r,e2 in out.get((mid,q),()):
                    m.charge("edge_reads")
                    if r in rs and r not in (l,mid):
                        m.charge("emissions");result.add((l,mid,r,e1,e2))
    elif direction=="reverse":
        for r in right:
            m.charge("lookups")
            for mid,e2 in inc.get((r,q),()):
                m.charge("edge_reads")
                if mid==r:continue
                m.charge("lookups")
                for l,e1 in inc.get((mid,p),()):
                    m.charge("edge_reads")
                    if l in ls and l not in (mid,r):
                        m.charge("emissions");result.add((l,mid,r,e1,e2))
    else:raise ValueError("direction")
    return result

def oracle(rows,recipe,domains):
    # Independent flat row scan, not EvidenceCore indexes or primitive executor.
    admitted=reference_active(rows,3)
    current={( (l,), () ) for l in domains[0]}
    for i,name in enumerate(recipe):
        for j,p in enumerate(PRIMITIVES[name]):
            current={(nodes+(r["object"],),ids+(r["id"],)) for nodes,ids in current for r in admitted
                     if r["subject"]==nodes[-1] and r["predicate"]==p and r["object"] not in nodes
                     and (j==0 or r["object"] in domains[i+1])}
    return current

def train():
    totals=defaultdict(Counter);records=[]
    for seed in TRAIN:
        for name in sorted(PRIMITIVES):
            for sizes in ((2,8),(5,5),(8,2)):
                rows,ds=fixture(seed,(name,),sizes,"train-"+name);ix=index(rows)
                ref=oracle(rows,(name,),ds);assert ref
                costs={}
                for d in ("forward","reverse"):
                    m=Meter();v=primitive(name,*ds,ix,d,m)
                    assert {((l,mid,r),(e1,e2)) for l,mid,r,e1,e2 in v}==ref
                    costs[d]=m.total
                    totals[name,bucket(*sizes)][d]+=m.total
                records.append(dict(seed=seed,primitive=name,sizes=sizes,cost=costs,witnesses=len(ref)))
    rules=[]
    for (name,b),cost in sorted(totals.items()):
        d=min(("forward","reverse"),key=lambda x:(cost[x],x))
        rules.append(dict(primitive=name,context=b,procedure=d,verified_work=dict(cost),episodes=len(TRAIN)))
    return dict(v=1,training=list(TRAIN),contracts={k:dict(predicates=list(v),input="left domain",output="right domain",scope="main",epoch=3,
            postcondition="all simple two-edge witnessed paths between declared domains") for k,v in PRIMITIVES.items()},
            rules=rules,composition="natural join on shared boundary entity; preserve complete path witnesses and global simplicity"),records

def load(skill):
    assert skill["v"]==1 and set(skill["training"])==set(TRAIN)
    assert not set(skill["training"])&set(TEST)
    assert {k:tuple(v["predicates"]) for k,v in skill["contracts"].items()}==PRIMITIVES
    d={}
    for r in skill["rules"]:
        key=(r["primitive"],r["context"]);assert key not in d and key[0] in PRIMITIVES and key[1] in BUCKETS
        assert r["procedure"] in ("forward","reverse");d[key]=r["procedure"]
    return d

def compose(recipe,ds,ix,mode,rules,cap=None):
    m=Meter(cap);current={( (l,), () ) for l in ds[0]};ambiguous=0
    try:
        for i,name in enumerate(recipe):
            m.charge("plan_reads")
            left,right=ds[i:i+2]
            if mode=="forward":d="forward"
            elif mode=="size_heuristic":d="forward" if len(left)<=len(right) else "reverse"
            else:
                m.charge("rule_reads");key=(name,bucket(len(left),len(right)))
                if key not in rules:m.charge("fallbacks")
                d=rules.get(key,"forward")
            rel=primitive(name,left,right,ix,d,m);by=defaultdict(list)
            for x in sorted(rel):m.charge("join_build");by[x[0]].append(x)
            nxt=set()
            for nodes,ids in sorted(current):
                m.charge("join_lookups")
                for _,mid,r,e1,e2 in by.get(nodes[-1],()):
                    m.charge("join_candidates")
                    if mid not in nodes and r not in nodes and mid!=r:
                        m.charge("join_emissions");nxt.add((nodes+(mid,r),ids+(e1,e2)))
            current=nxt
            if i<len(recipe)-1 and len({n[-1] for n,_ in current})>1:ambiguous+=1
        return current,True,m,ambiguous
    except Exhausted:return set(),False,m,ambiguous

def test_spec(seed,kind):
    recipes={"AB":"AB","BA":"BA","ABC":"ABC","CAB":"CAB","BCA":"BCA","ambiguous":"BC",
             "missing":"ACB","conflict":"BCA","historical":"CBA","foreign":"AC"}
    recipe=tuple(recipes[kind]);rng=Random(seed+sum(map(ord,kind)))
    sizes=[rng.choice((2,5,8)) for _ in range(len(recipe)+1)]
    return recipe,sizes

def evaluate(rows,recipe,ds,rules,seed,rep):
    ref=oracle(rows,recipe,ds)
    t=perf_counter_ns();ix=index(rows);index_ns=perf_counter_ns()-t
    assert ix[2]=={r["id"] for r in reference_active(rows,3)}
    order=list(ARMS);Random(seed*101+rep).shuffle(order);res={}
    for mode in order:
        t=perf_counter_ns();out,complete,m,amb=compose(recipe,ds,ix,mode,rules);elapsed=perf_counter_ns()-t
        assert complete and out==ref
        res[mode]=dict(m.m,work=m.total,ns=elapsed,witnesses=len(out),ambiguous_intermediate=amb)
    audit=Counter()
    if rep==0:
        for cap in CAPS:
            out,complete,m,_=compose(recipe,ds,ix,"learned",rules,cap)
            assert m.total<=cap and (out==ref if complete else not out)
            audit["budget_checks"]+=1;audit["incomplete"]+=not complete
        out,complete,m,_=compose(recipe,ds,ix,"learned",{})
        assert complete and out==ref and m.m["fallbacks"]==len(recipe)
        audit["fallback"]+=1
    return res,ref,audit,index_ns

def test(skill):
    rules=load(skill);tot=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};audit=Counter();raw=[];index_times=0
    for seed in TEST:
        for kind in KINDS:
            recipe,sizes=test_spec(seed,kind);rows,ds=fixture(seed,recipe,sizes,kind)
            for rep in range(REPEATS):
                res,ref,a,idx=evaluate(rows,recipe,ds,rules,seed+sum(map(ord,kind)),rep)
                for mode in ARMS:tot[rep][mode].update(res[mode])
                if rep==0:
                    audit.update(a);audit["cases"]+=1;audit["positive"]+=bool(ref);audit["unresolved"]+=not ref
                    audit["ambiguous_endpoints"]+=len({n[-1] for n,_ in ref})>1
                    audit["ambiguous_intermediate_cases"]+=res["learned"]["ambiguous_intermediate"]>0
                    index_times+=idx;raw.append(dict(seed=seed,kind=kind,recipe=recipe,sizes=sizes,arms=res))
                    for mode in ARMS:strata[kind][mode].update(res[mode])
                    if kind in ("missing","conflict","foreign"):assert not ref
                    # Alter a used final slot with a newer epoch. All evidence is recomputed.
                    if ref:
                        _,ids=min(ref);last=next(r for r in rows if r["id"]==ids[-1])
                        changed=rows+[dict(last,id="update-"+str(seed),object="outside-domain-"+str(seed),epoch=3)]
                        _,newref,_,_=evaluate(changed,recipe,ds,rules,seed,1)
                        assert newref!=ref;audit["temporal_updates"]+=1
    a={mode:{k:median([r[mode][k] for r in tot]) for k in sorted(set().union(*(set(r[mode]) for r in tot)))} for mode in ARMS}
    z=a["learned"];f=a["forward"];h=a["size_heuristic"]
    gate=dict(exact=True,novel_combinations=True,abstention=True,temporal=True,fallback=True,
              ambiguous_intermediate=audit["ambiguous_intermediate_cases"]>0,
              work_vs_forward=z["work"]<=.95*f["work"],
              work_vs_heuristic=z["work"]<=.95*h["work"],
              latency_vs_heuristic=z["ns"]<=.95*h["ns"],
              stratum_no_regression=all(v["learned"]["work"]<=1.1*v["size_heuristic"]["work"] for v in strata.values()))
    return dict(audit=dict(audit),summary=a,strata=strata,rounds=tot,raw=raw,common_index_ns_first_round=index_times,gate=gate,pass_gate=all(gate.values()))

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=digest(Path(__file__).read_bytes())
    if phase=="train":
        s,rec=train();s["source_sha256"]=source;p.write_bytes(canonical(s)+b"\n")
        result=dict(episodes=len(rec),rules=len(s["rules"]),records=rec)
    else:
        assert phase=="test";s=json.loads(p.read_bytes());assert s["source_sha256"]==source
        result=test(s)
    result.update(protocol=PROTOCOL,phase=phase,source_sha256=source,skill_sha256=digest(p.read_bytes()),unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

