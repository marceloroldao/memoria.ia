"""M14.0: conjunctive typed path goals with factorized witnesses."""
from collections import defaultdict
from random import Random
from time import perf_counter_ns
import json
from .latest_slot_recovery_gate import core,projection
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-conjunctive-goals-v1"
SEEDS=range(140001,140009)
WIDTHS=(4,16)
KINDS=("unique","ambiguous","disjoint","missing","conflict","historical","foreign","wrong_transit","convergent","triple","cycle","late")
BUDGETS=(4,16,64,256,1024)
CUTOFF=3

def fixture(seed,width,kind):
    rng=Random(seed*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    roots=[token() for _ in range(3 if kind=="triple" else 2)]
    shared,other=token(),token();rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"p{len(rows):06d}"))
    for j,root in enumerate(roots):
        for i in range(width):
            a,b=token(),token()
            add(root,"mentions" if kind=="wrong_transit" and j==1 else "connected_to",a)
            add(a,"located_at",b)
            if kind=="cycle":add(b,"connected_to",root)
            if i==width-1 or kind=="convergent" and i==0:
                endpoint=other if kind=="disjoint" and j==1 else shared
                if kind=="missing" and j==1:pass
                elif kind=="foreign" and j==1:add(b,TERMINAL,endpoint,1,"other")
                elif kind=="conflict" and j==1:
                    add(b,TERMINAL,endpoint,2);add(b,TERMINAL,other,2)
                elif kind=="historical" and j==1:
                    add(b,TERMINAL,other,1);add(b,TERMINAL,shared,2)
                else:add(b,TERMINAL,endpoint)
            elif kind=="ambiguous" and i==0:add(b,TERMINAL,other)
            elif kind!="late" and i==0:add(b,TERMINAL,token())
            else:add(b,"mentions",token())
    return rows,roots

class SharedExplorer(Explorer):
    def __init__(self,adj,source):
        self.adj=adj;self.frames=[(source,(source,),(),0)];self.proofs=set();self.inspected=0

def groups(proofs):
    by=defaultdict(set)
    for e,path in proofs:by[e].add(path)
    return by

def join(parts):
    indexed=[groups(p) for p in parts]
    common=set.intersection(*(set(x) for x in indexed))
    return {e:tuple(frozenset(x[e]) for x in indexed) for e in common}

def outcome(ends,complete):
    if len(ends)>=2:return "ambiguous"
    if not complete:return "incomplete"
    return "unique" if ends else "unresolved"

def evaluate(seed,width,kind):
    rows,roots=fixture(seed,width,kind)
    c=core(rows);active=projection(c)
    refs=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    expected=join(refs)
    expected_count=2 if kind=="ambiguous" else 0 if kind in ("disjoint","missing","conflict","foreign","wrong_transit") else 1
    assert len(expected)==expected_count
    adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    shared=[SharedExplorer(adj,s) for s in roots];separate=[Explorer(active,s) for s in roots]
    m=dict(cases=1,rows=len(rows),obligations=len(roots),checkpoints=0,exact_packets=0,exact_final=0,
        unsafe=0,naive_union_extra=0,naive_partial_unsafe=0,partial=0,early_ambiguous=0,
        shared_index_edges=len(active),separate_index_edges=len(active)*len(roots),
        forward=0,final_endpoints=len(expected),factorized_paths=0,cartesian_witnesses=0)
    prev=0
    for budget in BUDGETS:
        packets=[ex.advance(budget-prev) for ex in shared]
        controls=[ex.advance(budget-prev) for ex in separate]
        assert packets==controls and all(p["inspected"]<=budget for p in packets)
        assert all(a.frames==b.frames for a,b in zip(shared,separate))
        partial=join([p["proofs"] for p in packets]);complete=all(p["complete"] for p in packets)
        # Validate each factor independently, preserving obligation identity.
        for e,paths in partial.items():
            assert e in expected and all(p<=q for p,q in zip(paths,expected[e]))
        state=outcome(partial,complete);truth=outcome(expected,True)
        assert state in ("incomplete",truth)
        if complete:assert partial==expected
        m["unsafe"]+=int(state not in ("incomplete",truth))
        m["naive_partial_unsafe"]+=int(outcome(partial,True)!=truth)
        m["partial"]+=int(not complete);m["early_ambiguous"]+=int(not complete and state=="ambiguous")
        m["checkpoints"]+=1;m["exact_packets"]+=1;prev=budget
    assert complete and partial==expected;m["exact_final"]=1
    union=set().union(*(set(groups(p)) for p in refs))
    m["naive_union_extra"]=len(union-set(expected))
    m["forward"]=sum(x.inspected for x in shared)
    for paths in expected.values():
        m["factorized_paths"]+=sum(map(len,paths))
        product=1
        for p in paths:product*=len(p)
        m["cartesian_witnesses"]+=product
    return m

def main():
    groups_by_kind=defaultdict(list)
    for seed in SEEDS:
        for width in WIDTHS:
            for kind in KINDS:groups_by_kind[kind].append(evaluate(seed,width,kind))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups_by_kind.items()}
    summary["all"]=summarize([x for v in groups_by_kind.values() for x in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==192 and a["checkpoints"]==a["exact_packets"]==960
    assert a["unsafe"]==0 and a["naive_union_extra"]>0 and a["naive_partial_unsafe"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
