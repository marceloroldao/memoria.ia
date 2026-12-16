"""M17.1: experience-guided existential goal navigation, exact witnessed stopping."""
from collections import Counter,defaultdict
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
from heapq import heappush,heappop
import json,sys,hashlib
from .latest_slot_recovery_gate import core,projection
from .typed_endpoint_discovery_gate import reference_active
from .compositional_procedures_gate import Meter,Exhausted

TRAIN=tuple(range(171101,171107))
TEST=tuple(range(171201,171207))
KINDS=("familiar","merge","alternate","decoy","missing","conflict","historical","foreign")
ARMS=("breadth","graph","learned")
LIMIT=4
CAPS=(16,32,64,128,256,512)
TRANSIT=frozenset(("connected_to","belongs_to","located_at"))
V="has_voltage";S="has_status";READY="ready"
REPEATS=3
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":")).encode()

def fixture(seed,kind):
    rng=Random(seed*971+sum(map(ord,kind)))
    def tok():return "n"+format(rng.getrandbits(96),"024x")
    source=tok();rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id="e"+format(rng.getrandbits(96),"024x")))
    def goal(a,variant="valid"):
        v=tok();add(a,V,v)
        if variant=="conflict":add(a,V,tok())
        if variant=="foreign":add(a,S,READY,1,"other")
        else:add(a,S,READY)
        if variant=="historical":add(a,S,"offline",2);add(a,S,READY,4)
    # Opaque mixed branches, all facts visible only through an opened node.
    width=8 if seed%2 else 12
    for i in range(width):
        b,c,d=tok(),tok(),tok()
        add(source,"connected_to",b);add(b,"connected_to",c);add(c,"located_at",d)
        if i%3==0:add(d,V,tok()) # partial goal decoy
        if i%3==1:add(d,S,READY)
        if i%4==0:add(c,"connected_to",source)
        if i%5==0:add(b,"mentions",tok())
    b,c,d=tok(),tok(),tok()
    add(source,"belongs_to",b);add(b,"located_at",c);add(c,"connected_to",d)
    if kind=="familiar":goal(c)
    elif kind=="merge":
        x,y=tok(),tok();add(b,"connected_to",x);add(x,"located_at",y);add(c,"connected_to",y);goal(y)
    elif kind=="alternate":
        x,y=tok(),tok();add(source,"connected_to",x);add(x,"belongs_to",y);goal(y)
    elif kind=="decoy":
        add(c,V,tok());x=tok();add(d,"belongs_to",x);goal(x)
    elif kind=="conflict":goal(c,"conflict")
    elif kind=="historical":goal(c,"historical")
    elif kind=="foreign":goal(c,"foreign")
    elif kind=="missing":add(c,V,tok())
    else:raise ValueError(kind)
    rng.shuffle(rows)
    return rows,source

def prepare(rows):
    active=projection(core(rows));ref=reference_active(rows,3)
    assert {x.evidence_id for x in active}=={r["id"] for r in ref}
    adj=defaultdict(list)
    for x in active:adj[x.subject].append((x.predicate,x.object,x.evidence_id))
    for v in adj:adj[v].sort(key=lambda e:e[2])
    return adj,ref

def oracle(rows,source):
    # Independent relational expansion; each route must be simple, both
    # terminal witnesses must originate at the same reached anchor.
    reached=[((source,),(),())];out=set();prefixes=Counter();good=Counter()
    for depth in range(LIMIT+1):
        nxt=[]
        for nodes,ids,preds in reached:
            u=nodes[-1];prefixes[preds]+=1
            vs=[r for r in rows if r["subject"]==u and r["predicate"]==V]
            ss=[r for r in rows if r["subject"]==u and r["predicate"]==S and r["object"]==READY]
            for v in vs:
                for s in ss:
                    out.add((u,v["object"],ids,v["id"],s["id"]))
                    for k in range(len(preds)+1):good[preds[:k]]+=1
            if depth<LIMIT:
                for r in rows:
                    if r["subject"]==u and r["predicate"] in TRANSIT and r["object"] not in nodes:
                        nxt.append((nodes+(r["object"],),ids+(r["id"],),preds+(r["predicate"],)))
        reached=nxt
    return out,prefixes,good

def search(adj,source,arm,policy,cap=None,all_proofs=False):
    m=Meter(cap);t=perf_counter_ns();front=[];serial=0;proofs=set();paths={}
    def push(nodes,ids,preds,rarity=0):
        nonlocal serial
        m.charge("frontier_push");depth=len(ids)
        if arm=="breadth":rank=(depth,0)
        elif arm=="graph":rank=(rarity,-depth)
        else:
            m.charge("policy_reads");hit,total=policy.get(preds,(0,0))
            # Success mass per explored prefix; unseen neutral. No identifiers.
            rank=(-(hit+1)/(total+2),-depth)
        serial+=1;heappush(front,(rank,serial,nodes,ids,preds))
    try:
        push((source,),(),())
        while front:
            m.charge("frontier_pop");_,_,nodes,ids,preds=heappop(front)
            u=nodes[-1];m.charge("node_opens");children=[];vs=[];ss=[];counts=Counter()
            for p,v,eid in adj.get(u,()):
                m.charge("edge_reads")
                if p==V:vs.append((v,eid))
                elif p==S and v==READY:ss.append(eid)
                elif p in TRANSIT and v not in nodes and len(ids)<LIMIT:
                    children.append((p,v,eid))
                    if arm=="graph":m.charge("rarity_counts");counts[p]+=1
            for v,vid in vs:
                for sid in ss:
                    m.charge("proof_emissions");proof=(u,v,ids,vid,sid);proofs.add(proof);paths[proof]=preds
                    if not all_proofs:return "witnessed",proofs,paths,dict(m.m,work=m.total,ns=perf_counter_ns()-t)
            for p,v,eid in children:
                push(nodes+(v,),ids+(eid,),preds+(p,),counts[p])
        return ("complete" if all_proofs else "absent"),proofs,paths,dict(m.m,work=m.total,ns=perf_counter_ns()-t)
    except Exhausted:return "incomplete",set(),{},dict(m.m,work=m.total,ns=perf_counter_ns()-t)

def train(path):
    hits=Counter();visits=Counter();audit=Counter();records=[]
    for seed in TRAIN:
        for kind in ("familiar","missing","conflict","decoy"):
            rows,s=fixture(seed,kind);adj,ref=prepare(rows);truth,prefixes,_=oracle(ref,s)
            status,proofs,paths,m=search(adj,s,"breadth",{},all_proofs=True)
            assert status=="complete" and proofs==truth
            # Prefix exposure measured from exhaustive verified training traversal;
            # positive credit comes only from actual emitted witness paths.
            visits.update(prefixes)
            for preds in paths.values():
                for k in range(len(preds)+1):hits[preds[:k]]+=1
            audit["episodes"]+=1;audit["positive"]+=bool(truth);audit["proofs"]+=len(proofs);audit["work"]+=m["work"]
            records.append(dict(seed=seed,kind=kind,proofs=len(proofs),work=m["work"]))
    rules=[dict(prefix=list(p),hits=hits[p],visits=v) for p,v in sorted(visits.items())]
    data=dict(protocol="mcn-m17.1-navigation-v1",source_sha256=digest(Path(__file__).read_bytes()),training=list(TRAIN),rules=rules)
    path.write_bytes(canonical(data)+b"\n")
    return dict(audit=audit,records=records,rules=rules)

def test(path):
    frozen=json.loads(path.read_bytes());assert frozen["source_sha256"]==digest(Path(__file__).read_bytes()) and frozen["training"]==list(TRAIN)
    assert not set(TRAIN)&set(TEST)
    policy={tuple(r["prefix"]):(r["hits"],r["visits"]) for r in frozen["rules"]}
    audit=Counter();records=[];tot=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};coverage={str(c):{a:Counter() for a in ARMS} for c in CAPS}
    for seed in TEST:
        for kind in KINDS:
            rows,s=fixture(seed,kind);adj,ref=prepare(rows);truth,_,_=oracle(ref,s)
            assert bool(truth)==(kind in ("familiar","merge","alternate","decoy"))
            audit["cases"]+=1;audit["positive"]+=bool(truth);audit["oracle_proofs"]+=len(truth)
            for rep in range(REPEATS):
                order=list(ARMS);Random(seed*13+rep+len(kind)).shuffle(order);res={}
                for arm in order:
                    state,proofs,paths,m=search(adj,s,arm,policy)
                    assert state==("witnessed" if truth else "absent") and proofs<=truth
                    assert len(proofs)==int(bool(truth))
                    res[arm]=dict(m,status=state,proofs=len(proofs));tot[rep][arm].update(m)
                if rep==0:
                    audit["existential_parity"]+=len(ARMS)
                    for arm in ARMS:strata[kind][arm].update({k:v for k,v in res[arm].items() if isinstance(v,int)})
                    records.append(dict(seed=seed,kind=kind,truth=len(truth),arms=res))
            for arm in ARMS:
                state,proofs,_,m=search(adj,s,arm,policy,all_proofs=True)
                assert state=="complete" and proofs==truth;audit["exhaustive_parity"]+=1
                for cap in CAPS:
                    state,proofs,_,m=search(adj,s,arm,policy,cap)
                    assert m["work"]<=cap and proofs<=truth
                    assert state=="incomplete" or state==("witnessed" if truth else "absent")
                    if state=="incomplete":assert not proofs
                    coverage[str(cap)][arm][state]+=1;coverage[str(cap)][arm]["work"]+=m["work"]
                    audit["budget_checks"]+=1;audit["budget_incomplete"]+=state=="incomplete"
            # Temporal change of the qualifying status, and input order change.
            changed=list(rows)
            for r in ref:
                if r["predicate"]==S and r["object"]==READY:
                    changed.append(dict(r,id="new-"+r["id"],object="offline",epoch=3))
            ni,nr=prepare(changed);nt,_,_=oracle(nr,s)
            state,proofs,_,_=search(ni,s,"learned",policy,all_proofs=True);assert state=="complete" and proofs==nt
            audit["updates"]+=1;audit["changed"]+=nt!=truth
            ri,rr=prepare(list(reversed(rows)));state,proofs,_,_=search(ri,s,"learned",policy,all_proofs=True)
            assert state=="complete" and proofs==truth;audit["reorder"]+=1
    summary={a:{k:median([r[a][k] for r in tot]) for k in sorted(set().union(*(set(r[a]) for r in tot)))} for a in ARMS}
    l,b,g=(summary[a] for a in ("learned","breadth","graph"))
    pos=lambda a:sum(strata[k][a]["work"] for k in KINDS[:4])
    gate=dict(existential_exact=True,exhaustive_exact=True,budget=True,temporal=True,reorder=True,
        work_vs_breadth=l["work"]<=.95*b["work"],work_vs_graph=l["work"]<=.95*g["work"],
        positive_work_vs_graph=pos("learned")<=.95*pos("graph"),
        coverage_128=coverage["128"]["learned"]["witnessed"]>=coverage["128"]["graph"]["witnessed"],
        latency_vs_graph=l["ns"]<=.95*g["ns"],
        strata=all(v["learned"]["work"]<=1.1*v["graph"]["work"] for v in strata.values()))
    return dict(audit=audit,summary=summary,strata=strata,coverage=coverage,records=records,gate=gate,pass_gate=all(gate.values()),test_seeds=TEST)
def main():
    phase,p=sys.argv[1:3];p=Path(p)
    r=train(p) if phase=="train" else test(p)
    r.update(protocol="mcn-m17.1-navigation-v1",phase=phase,source_sha256=digest(Path(__file__).read_bytes()),policy_sha256=digest(p.read_bytes()),provider_calls=0)
    print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
