"""M13.8 — cached goal dependencies under a trusted append-only event stream."""
from collections import defaultdict,deque
from copy import deepcopy
import json
from random import Random
from memoria_resolutiva.evidence_core import EvidenceCore
from .budgeted_route_discovery_gate import Explorer,LIMIT,fixture
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-append-dependency-reuse-v1"
SEEDS=range(138001,138005)
WIDTHS=(4,12,24)
REGIMES=("irrelevant","sparse","frequent")
BATCHES=12
CAP=64
CUTOFF=3

def observe(core,r):
    core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],
        source_text=json.dumps(r,sort_keys=True,separators=(",",":")),namespace=r["namespace"],epoch=r["epoch"])

def dependencies(ex,source):
    # Include empty adjacency and rejected-edge subjects; min-depth reachability
    # overapproximates simple paths. Terminal edges never extend the region.
    seen={source};q=deque([(source,0)]);scans=0
    while q:
        node,depth=q.popleft()
        for e in ex.adj.get(node,()):
            scans+=1
            if depth+1<LIMIT and e.predicate in TRANSIT and e.object not in seen:
                seen.add(e.object);q.append((e.object,depth+1))
    return frozenset(seen),scans

def validate_batch(batch,next_seq,ids):
    if not batch:raise ValueError("empty batch")
    new=set()
    for i,(seq,r) in enumerate(batch):
        if type(seq)!=int or seq!=next_seq+i:raise ValueError("stream gap or replay")
        if r["id"] in ids or r["id"] in new:raise ValueError("duplicate evidence ID")
        new.add(r["id"])
    return new

def batches(seed,regime,rows,source):
    rng=Random(seed);seq=len(rows);d=rows[2]["object"];branch=None;changes=0
    def token():return "extra"+format(rng.getrandbits(64),"016x")
    for step in range(BATCHES):
        batch=[]
        def add(s,p,o,epoch=1,ns="main"):
            nonlocal seq
            batch.append((seq,dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"z{seq:06d}")));seq+=1
        add(token(),"mentions",token())
        relevant=regime=="frequent" or regime=="sparse" and step in (3,4,8,9)
        if relevant:
            phase=changes%4;changes+=1
            if phase==0:
                branch=token();add(source,"connected_to",branch)
            elif phase==1:
                assert branch is not None;add(branch,TERMINAL,token())
            elif phase==2:add(d,TERMINAL,token())
            else:add(source,"mentions",token())
        elif step%3==0:add(token(),"connected_to",token())
        elif step%3==1:add(source,"connected_to",token(),4)
        else:add(source,"connected_to",token(),1,"other")
        yield batch,relevant

def run_case(seed,width,regime):
    rows,source,cutoff=fixture(seed,"convergent",width)
    assert cutoff==CUTOFF
    rows=deepcopy(rows);core=EvidenceCore()
    ids={r["id"] for r in rows};assert len(ids)==len(rows)
    for r in rows:observe(core,r)
    active=core.active_edges(namespace="main",epoch=CUTOFF)
    ex=Explorer(active,source);ex.advance(CAP)
    deps,scans=dependencies(ex,source)
    m=dict(cases=1,updates=0,reused=0,restarted=0,exact_packets=0,
           exact_final_proofs=0,partial_packets=0,completed_packets=0,
           baseline_forward=ex.inspected,policy_forward=ex.inspected,
           baseline_index=len(active),policy_index=len(active),
           dependency_scans=scans,dependency_nodes=len(deps),delta_checks=0,
           initial_id_index=len(ids),validation_events=0,changed_answers=0,
           changed_proof_sets=0,negative_checks=0)
    prior_ref=reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
    for batch,expected_restart in batches(seed,regime,rows,source):
        next_seq=len(rows)
        # Explicit reject-before-mutation controls on first batch.
        if m["updates"]==0:
            for bad in ([(next_seq+1,batch[0][1])],
                        [(next_seq,dict(batch[0][1],id=rows[0]["id"]))]):
                try:validate_batch(bad,next_seq,ids)
                except ValueError:m["negative_checks"]+=1
                else:raise AssertionError("bad stream accepted")
        added=validate_batch(batch,next_seq,ids);m["validation_events"]+=len(batch)
        affected=False
        for _,r in batch:
            m["delta_checks"]+=1
            if r["namespace"]=="main" and r["epoch"]<=CUTOFF and r["subject"] in deps:
                affected=True
        assert affected==expected_restart
        for _,r in batch:observe(core,r);rows.append(deepcopy(r))
        ids.update(added)
        # Fresh full projection and traversal are the audit/control. The policy
        # accesses this projection only on invalidation; otherwise keeps its
        # original immutable adjacency and cursor, not a relabelled old BDR head.
        active=core.active_edges(namespace="main",epoch=CUTOFF)
        baseline=Explorer(active,source);baseline.advance(CAP)
        m["baseline_index"]+=len(active);m["baseline_forward"]+=baseline.inspected
        if affected:
            ex=Explorer(active,source);ex.advance(CAP)
            deps,scans=dependencies(ex,source)
            m["policy_index"]+=len(active);m["policy_forward"]+=ex.inspected
            m["dependency_scans"]+=scans;m["dependency_nodes"]+=len(deps)
            m["restarted"]+=1
        else:m["reused"]+=1
        assert ex.packet()==baseline.packet() and ex.frames==baseline.frames
        m["exact_packets"]+=1;m["updates"]+=1
        m["partial_packets"]+=int(not ex.packet()["complete"])
        m["completed_packets"]+=int(ex.packet()["complete"])
        # Independent relational oracle at every update, including full proof
        # enumeration beyond cap; copy keeps policy cursor unchanged.
        ref=reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
        check=deepcopy(ex);check.advance(100000)
        assert check.packet()["complete"] and check.proofs==ref
        assert ex.proofs<=ref
        m["exact_final_proofs"]+=1
        m["changed_answers"]+=int({e for e,_ in ref}!={e for e,_ in prior_ref})
        m["changed_proof_sets"]+=int(ref!=prior_ref);prior_ref=ref
    return m

def main():
    groups=defaultdict(list)
    for s in SEEDS:
        for w in WIDTHS:
            for r in REGIMES:groups[r].append(run_case(s,w,r))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()}
    summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==36 and a["updates"]==a["exact_packets"]==a["exact_final_proofs"]==432
    assert a["reused"]==240 and a["restarted"]==192 and a["negative_checks"]==72
    assert a["partial_packets"]>0 and a["completed_packets"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
