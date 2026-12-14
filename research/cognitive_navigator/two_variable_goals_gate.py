"""M14.5: two-variable typed goals with explicitly witnessed connecting relation."""
from collections import defaultdict
from random import Random
import json
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-two-variable-goals-v1"
SEEDS=range(140501,140509)
WIDTHS=(4,16)
KINDS=("unique","ambiguous","disjoint","wrong_direction","wrong_predicate","historical","future","conflict","foreign","duplicate","convergence","missing")
BUDGETS=(4,16,64,256,1024)
BRIDGE="belongs_to"

def fixture(seed,width,kind):
    rng=Random(seed*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    a,b,z=token(),token(),token()
    xs=[token() for _ in range(width)];ys=[token() for _ in range(width)];rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"p{len(rows):06d}"))
    for root,ends in ((a,xs),(b,ys)):
        for i,e in enumerate(ends):
            n=token();add(root,"connected_to",n)
            if kind=="missing" and root==b and i==width-1:add(n,"mentions",e)
            else:add(n,TERMINAL,e)
            if kind=="convergence" and i==width-1:
                q=token();add(root,"connected_to",q);add(q,TERMINAL,e)
    x,y=xs[-1],ys[-1]
    for u in xs[:-1]:add(u,BRIDGE,z)
    if kind=="ambiguous":
        # Replace the first irrelevant bridge at a later epoch.
        add(xs[0],BRIDGE,ys[0],2);add(x,BRIDGE,y)
    elif kind=="disjoint":add(x,BRIDGE,z)
    elif kind=="wrong_direction":add(y,BRIDGE,x)
    elif kind=="wrong_predicate":add(x,"mentions",y)
    elif kind=="historical":add(x,BRIDGE,z,1);add(x,BRIDGE,y,2)
    elif kind=="future":add(x,BRIDGE,z,1);add(x,BRIDGE,y,4)
    elif kind=="conflict":add(x,BRIDGE,y,2);add(x,BRIDGE,z,2)
    elif kind=="foreign":add(x,BRIDGE,y,1,"other")
    else:
        add(x,BRIDGE,y)
        if kind=="duplicate":add(x,BRIDGE,y)
    return rows,a,b

def independent(rows,a,b):
    left=reference(rows,a,CUTOFF,TRANSIT,TERMINAL,LIMIT)
    right=reference(rows,b,CUTOFF,TRANSIT,TERMINAL,LIMIT)
    # Independent enumerative reference, retains every triple of witnesses.
    bridges=[r for r in reference_active(rows,CUTOFF) if r["predicate"]==BRIDGE]
    full={(x,y,p,r["id"],q) for x,p in left for y,q in right for r in bridges if r["subject"]==x and r["object"]==y}
    return full,left,right

def factor(triples):
    d={}
    for x,y,p,w,q in triples:
        l,m,r=d.setdefault((x,y),(set(),set(),set()))
        l.add(p);m.add(w);r.add(q)
    return d

def expand(d):
    return {(x,y,p,w,q) for (x,y),(ps,ws,qs) in d.items() for p in ps for w in ws for q in qs}

def bind(left,right,bridges):
    ls,rs=groups(left),groups(right);out={};probes=0
    for x,ps in ls.items():
        for y,ws in bridges.get(x,{}).items():
            probes+=1
            if y in rs:out[(x,y)]=(set(ps),set(ws),set(rs[y]))
    return out,probes

def status(d,complete):
    if len(d)>=2:return "ambiguous"
    if not complete:return "incomplete"
    return "unique" if d else "unresolved"

def evaluate(seed,width,kind):
    rows,a,b=fixture(seed,width,kind);active=projection(core(rows))
    full,left,right=independent(rows,a,b);expected=factor(full)
    n=2 if kind=="ambiguous" else 0 if kind in ("disjoint","wrong_direction","wrong_predicate","future","conflict","foreign","missing") else 1
    assert len(expected)==n and expand(expected)==full
    adj=defaultdict(list);bridges=defaultdict(lambda:defaultdict(set))
    for e in active:
        adj[e.subject].append(e)
        if e.predicate==BRIDGE:bridges[e.subject][e.object].add(e.evidence_id)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    exs=[SharedExplorer(adj,s) for s in (a,b)]
    m=dict(cases=1,rows=len(rows),checkpoints=0,exact_final=0,unsafe=0,partial=0,exact_checkpoint=0,
        bridge_index_edge_reads=len(active),bridge_records=sum(len(ws) for d in bridges.values() for ws in d.values()),
        bridge_probes=0,cartesian_candidate_pairs=0,final_bridge_probes=0,final_cartesian_pairs=0,
        extra_unfiltered_pairs=0,final_bindings=n,factorized_witnesses=0,expanded_witnesses=len(full),forward=0)
    prev=0
    for cap in BUDGETS:
        p,q=[ex.advance(cap-prev) for ex in exs];prev=cap
        d,probes=bind(p["proofs"],q["proofs"],bridges)
        complete=p["complete"] and q["complete"]
        # Independent partial reference restricts the complete witness triples
        # to paths actually witnessed at this checkpoint.
        partial={(x,y,l,w,r) for x,y,l,w,r in full if (x,l) in p["proofs"] and (y,r) in q["proofs"]}
        assert expand(d)==partial and d==factor(partial)
        assert status(d,complete) in ("incomplete",status(expected,True))
        if complete:assert d==expected
        m["bridge_probes"]+=probes;m["cartesian_candidate_pairs"]+=len(groups(p["proofs"]))*len(groups(q["proofs"]))
        m["checkpoints"]+=1;m["exact_checkpoint"]+=1;m["partial"]+=int(not complete)
    assert complete and exs[0].proofs==left and exs[1].proofs==right and d==expected
    m["exact_final"]=1;m["final_bridge_probes"]=probes
    m["final_cartesian_pairs"]=len(groups(left))*len(groups(right))
    m["extra_unfiltered_pairs"]=m["final_cartesian_pairs"]-len(expected)
    m["factorized_witnesses"]=sum(sum(map(len,parts)) for parts in expected.values())
    m["forward"]=sum(ex.inspected for ex in exs)
    return m

def main():
    cases=defaultdict(list)
    for seed in SEEDS:
        for width in WIDTHS:
            for kind in KINDS:cases[kind].append(evaluate(seed,width,kind))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in cases.items()}
    summary["all"]=summarize([r for v in cases.values() for r in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==192 and a["checkpoints"]==a["exact_checkpoint"]==960
    assert a["unsafe"]==0 and a["extra_unfiltered_pairs"]>0 and a["final_bridge_probes"]<a["final_cartesian_pairs"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
