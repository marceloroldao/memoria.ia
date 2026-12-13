"""M13.7P: sufficient reachable-projection equality for safe cursor migration."""
from collections import defaultdict,deque
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import json
from .native_checkpoint import StateStore,CheckpointError
from .native_route_cursor_gate import encode,restore
from .native_route_snapshot_gate import fixture as base_fixture,graph,KINDS as BASE
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-reachable-projection-reuse-v1"
EXTRA=("reachable_dead","reordered","changed_id","foreign","new_branch")
KINDS=BASE+EXTRA
SEEDS=range(137001,137013)

def fixture(seed,kind):
    if kind in BASE:return base_fixture(seed,kind)
    old,_,source,cutoff,_=base_fixture(seed,"irrelevant")
    new=deepcopy(old)
    rng=Random(seed)
    def token():return "extra"+format(rng.getrandbits(64),"016x")
    def add(s,p,o,ns="main"):
        new.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace=ns,id="extra-"+str(len(new))))
    if kind=="reachable_dead":add(old[3]["object"],"mentions",token())
    elif kind=="reordered":rng.shuffle(new)
    elif kind=="changed_id":new[1]["id"]="changed-proof-id"
    elif kind=="foreign":add(source,"connected_to",token(),"other")
    elif kind=="new_branch":
        x=token();add(source,"connected_to",x);add(x,TERMINAL,token())
    return old,new,source,cutoff,cutoff

def certificate(old,new,source):
    # Compare full sorted outgoing lists, even rejected edges, because cursor
    # offsets and inspection counts depend on them. Visit transit-reachable
    # nodes at their minimum depth (overapproximates simple-path reachability).
    a,b=defaultdict(list),defaultdict(list)
    for e in old:a[e.subject].append(e)
    for e in new:b[e.subject].append(e)
    for adj in (a,b):
        for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    seen={source};q=deque([(source,0)])
    counts=dict(indexed_edges=len(old)+len(new),compared_nodes=0,compared_edges=0,transit_scan=0)
    while q:
        node,d=q.popleft();x,y=a[node],b[node]
        counts["compared_nodes"]+=1
        if len(x)!=len(y):return False,counts
        for e,f in zip(x,y):
            counts["compared_edges"]+=1
            if e!=f:return False,counts
        if d+1<LIMIT:
            for e in x:
                counts["transit_scan"]+=1
                if e.predicate in TRANSIT and e.object not in seen:
                    seen.add(e.object);q.append((e.object,d+1))
    return True,counts

def evaluate(root,seed,kind):
    old,new,source,cutoff,new_cutoff=fixture(seed,kind)
    old_edges,old_binding=graph(old,source,cutoff)
    new_edges,new_binding=graph(new,source,new_cutoff)
    assert old_binding!=new_binding
    ref=reference(new,source,new_cutoff,TRANSIT,TERMINAL,LIMIT)
    ex=Explorer(old_edges,source);ex.advance(0)
    with StateStore(root/"old") as store:assert store.save(encode(ex,0,old_binding))
    ex.advance(4);saved=encode(ex,1,old_binding)
    with StateStore(root/"old") as store:assert store.save(saved)
    with StateStore(root/"old") as store:
        assert store.load()==saved
        try:restore(saved,new_edges,source,new_binding)
        except CheckpointError:pass
        else:raise AssertionError("raw changed binding accepted")
        permitted,counts=certificate(old_edges,new_edges,source)
        assert store.load()==saved
    baseline=Explorer(new_edges,source)
    baseline.advance(4)
    baseline_partial=encode(baseline,1,new_binding)
    baseline.advance(12)
    assert baseline.packet()["complete"] and baseline.proofs==ref
    if permitted:
        # New independent store, never overwrite prior run. Store ordinal zero
        # cannot carry a nonzero inspection count; record new initial checkpoint
        # then migrate the certified ordinal-one cursor without forward replay.
        migrated=deepcopy(saved);migrated["run_id"]=new_binding
        assert migrated==baseline_partial
        resumed=restore(migrated,new_edges,source,new_binding)
        initial=Explorer(new_edges,source);initial.advance(0)
        with StateStore(root/"new") as store:
            assert store.save(encode(initial,0,new_binding));assert store.save(migrated)
        with StateStore(root/"new") as store:resumed=restore(store.load(),new_edges,source,new_binding)
        reused=resumed.inspected
    else:
        resumed=Explorer(new_edges,source);resumed.advance(0)
        with StateStore(root/"new") as store:assert store.save(encode(resumed,0,new_binding))
        resumed.advance(4)
        with StateStore(root/"new") as store:assert store.save(encode(resumed,1,new_binding))
        reused=0
    resumed.advance(12)
    final=encode(resumed,2,new_binding)
    with StateStore(root/"new") as store:
        assert store.save(final);assert store.load()==final
    assert resumed.packet()==baseline.packet() and resumed.proofs==ref
    assert final==encode(baseline,2,new_binding)
    with StateStore(root/"old") as store:assert store.load()==saved
    return dict(reused=int(permitted),restarted=int(not permitted),exact=1,
        saved_forward=reused,baseline_forward=baseline.inspected,
        actual_forward=resumed.inspected-reused,old_unchanged=1,
        **counts)

def main():
    results=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-reuse-") as tmp:
        for seed in SEEDS:
            for kind in KINDS:results[kind].append(evaluate(Path(tmp)/f"{seed}-{kind}",seed,kind))
    def summarize(rs):return dict(cases=len(rs),**{k:sum(r[k] for r in rs) for k in rs[0]})
    summary={k:summarize(v) for k,v in results.items()}
    summary["all"]=summarize([r for v in results.values() for r in v])
    assert summary["all"]["cases"]==156
    for kind in KINDS:
        assert summary[kind]["reused"]==(12 if kind in ("irrelevant","future","reordered","foreign") else 0)
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
