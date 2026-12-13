"""M13.6P: conservative cursor invalidation on changed premise snapshots."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import json
from memoria_resolutiva.evidence_core import EvidenceCore
from .native_checkpoint import StateStore,canonical,digest,CheckpointError
from .native_route_cursor_gate import encode,restore,PROTOCOL as CURSOR_PROTOCOL
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-route-snapshot-invalidation-v1"
KINDS=("irrelevant","future","new_endpoint","supersede","conflict","connect","remove_link","cutoff_advance")
SEEDS=range(136001,136013)
BUDGET=4

def fixture(seed,kind):
    rng=Random(seed*31+KINDS.index(kind))
    n=["n"+format(rng.getrandbits(64),"016x") for _ in range(12)]
    a,b,c,d,e,f,g,h=n[:8]
    rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"p{len(rows):04d}"))
    add(a,"connected_to",b);add(b,TERMINAL,c)
    add(a,"connected_to",d);add(d,"located_at",e)
    if kind=="cutoff_advance":add(e,TERMINAL,f,4)
    for i in range(8,11):add(n[i],"connected_to",n[i+1])
    old=deepcopy(rows);cutoff=3;new_cutoff=3
    if kind=="irrelevant":add(g,"located_at",h)
    elif kind=="future":add(e,TERMINAL,f,4)
    elif kind in ("new_endpoint","connect"):add(e,TERMINAL,f if kind=="new_endpoint" else c)
    elif kind=="supersede":add(b,TERMINAL,f,2)
    elif kind=="conflict":add(b,TERMINAL,f,1)
    elif kind=="remove_link":rows=[r for r in rows if r["id"]!="p0000"]
    elif kind=="cutoff_advance":new_cutoff=5
    return old,rows,a,cutoff,new_cutoff

def graph(rows,source,cutoff):
    core=EvidenceCore()
    for r in rows:core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],
        source_text=canonical(r).decode(),namespace=r["namespace"],epoch=r["epoch"])
    edges=core.active_edges(namespace="main",epoch=cutoff)
    binding=digest(canonical(dict(protocol=CURSOR_PROTOCOL,rows=rows,source=source,cutoff=cutoff,
        namespace="main",transit=sorted(TRANSIT),terminal=TERMINAL,limit=LIMIT)))
    return edges,binding

def evaluate(root,seed,kind):
    old,new,source,cutoff,new_cutoff=fixture(seed,kind)
    old_edges,old_binding=graph(old,source,cutoff)
    new_edges,new_binding=graph(new,source,new_cutoff)
    assert old_binding!=new_binding
    ref_old=reference(old,source,cutoff,TRANSIT,TERMINAL,LIMIT)
    ref_new=reference(new,source,new_cutoff,TRANSIT,TERMINAL,LIMIT)
    ex=Explorer(old_edges,source);ex.advance(0)
    initial=encode(ex,0,old_binding)
    with StateStore(root/"old") as store:assert store.save(initial)
    ex.advance(BUDGET);state=encode(ex,1,old_binding)
    with StateStore(root/"old") as store:assert store.save(state)
    with StateStore(root/"old") as store:
        loaded=store.load();assert loaded==state
        same=restore(loaded,old_edges,source,old_binding)
        assert same.packet()==ex.packet()
        try:restore(loaded,new_edges,source,new_binding)
        except CheckpointError:rejected=1
        else:raise AssertionError("stale cursor accepted")
        assert store.load()==state
        same.advance(256)
        assert same.packet()["complete"] and same.proofs==ref_old
    # Separate new run: never relabel the old checkpoint as current.
    fresh=Explorer(new_edges,source);fresh.advance(0)
    with StateStore(root/"new") as store:assert store.save(encode(fresh,0,new_binding))
    fresh.advance(BUDGET)
    with StateStore(root/"new") as store:assert store.save(encode(fresh,1,new_binding))
    with StateStore(root/"new") as store:
        fresh=restore(store.load(),new_edges,source,new_binding)
        fresh.advance(12);assert store.save(encode(fresh,2,new_binding))
        assert fresh.packet()["complete"] and fresh.proofs==ref_new
    old_ends={e for e,_ in ref_old};new_ends={e for e,_ in ref_new}
    return dict(rejected=rejected,old_proofs=len(ref_old),new_proofs=len(ref_new),
        changed_proofs=int(ref_old!=ref_new),changed_endpoints=int(old_ends!=new_ends),
        stale_partial_proofs=len(ex.proofs-ref_new),new_inspections=fresh.inspected,
        old_checkpoint_unchanged=1,new_complete=1)

def main():
    results=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-snapshot-") as tmp:
        for seed in SEEDS:
            for kind in KINDS:results[kind].append(evaluate(Path(tmp)/f"{seed}-{kind}",seed,kind))
    def summarize(rs):return dict(cases=len(rs),**{k:sum(r[k] for r in rs) for k in rs[0]})
    summary={k:summarize(v) for k,v in results.items()}
    summary["all"]=summarize([r for v in results.values() for r in v])
    assert summary["all"]["cases"]==96 and summary["all"]["rejected"]==96
    assert summary["irrelevant"]["changed_proofs"]==summary["future"]["changed_proofs"]==0
    assert summary["connect"]["changed_endpoints"]==0 and summary["connect"]["changed_proofs"]==12
    for k in ("new_endpoint","supersede","conflict","remove_link","cutoff_advance"):
        assert summary[k]["changed_endpoints"]==12
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
