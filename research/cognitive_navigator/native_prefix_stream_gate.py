"""M13.10P: native durable prefix state on trusted ordered append streams."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from .native_checkpoint import StateStore,FORMAT,canonical,digest,CheckpointError
from .incremental_prefix_reuse_gate import SubjectProjection,PrefixExplorer,late_batches,audit_projection
from .append_dependency_reuse_gate import batches,observe,validate_batch,CAP,CUTOFF
from .budgeted_route_discovery_gate import Explorer,fixture,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from memoria_resolutiva.evidence_core import EvidenceCore

PROTOCOL="mcn-native-prefix-stream-v1"
SEEDS=(140001,140002)
WIDTHS=(4,24)
REGIMES=("irrelevant","sparse","frequent","late")
STEPS=12

def goal(source):
    return dict(source=source,namespace="main",cutoff=CUTOFF,transit=sorted(TRANSIT),terminal=TERMINAL,limit=LIMIT,cap=CAP)

def run_id(source,initial):
    return digest(canonical(dict(protocol=PROTOCOL,goal=goal(source),initial=initial)))

def serialize(ex,rows,source,initial_count,step):
    return dict(format=FORMAT,protocol=PROTOCOL,run_id=run_id(source,rows[:initial_count]),cursor=step,
        goal=goal(source),initial_count=initial_count,next_seq=len(rows),rows=rows,
        snapshot_sha=digest(canonical(rows)),inspected=ex.inspected,
        frames=[[node,list(nodes),list(ids),i] for node,nodes,ids,i in ex.frames],
        proofs=[[end,list(ids)] for end,ids in sorted(ex.proofs)],
        touched=sorted(ex.touched),reads=ex.reads)

def restore(state,source,expected_run):
    # Trusted writer and StateStore atomic integrity, not adversarial
    # completeness authentication. No replay of inspected prefix.
    keys={"format","protocol","run_id","cursor","goal","initial_count","next_seq","rows",
          "snapshot_sha","inspected","frames","proofs","touched","reads"}
    if set(state)!=keys or state["format"]!=FORMAT or state["protocol"]!=PROTOCOL or state["goal"]!=goal(source) or state["run_id"]!=expected_run:
        raise CheckpointError("prefix identity mismatch")
    rows=state["rows"];step=state["cursor"];n=state["initial_count"]
    if type(step)!=int or not 0<=step<=STEPS or type(n)!=int or n<1 or len(rows)!=n+2*step or state["next_seq"]!=len(rows):
        raise CheckpointError("invalid stream cursor")
    if state["snapshot_sha"]!=digest(canonical(rows)) or run_id(source,rows[:n])!=expected_run:
        raise CheckpointError("invalid snapshot binding")
    if len({r["id"] for r in rows})!=len(rows):
        raise CheckpointError("duplicate observation IDs")
    count=state["inspected"];reads=state["reads"]
    if type(count)!=int or not 0<=count<=CAP or type(reads)!=int or reads<count:
        raise CheckpointError("invalid prefix counters")
    proj=SubjectProjection(rows);ex=PrefixExplorer(proj.adj,source)
    byid={e.evidence_id:e for es in proj.adj.values() for e in es}
    def walk(ids,terminal):
        node=source;nodes=[source]
        if len(ids)>LIMIT or terminal and not ids:raise CheckpointError("invalid proof length")
        for i,eid in enumerate(ids):
            e=byid.get(eid)
            if e is None or e.subject!=node or e.object in nodes:raise CheckpointError("invalid path continuity")
            if terminal and i==len(ids)-1:
                if e.predicate!=TERMINAL:raise CheckpointError("invalid terminal")
            elif e.predicate not in TRANSIT:raise CheckpointError("invalid transit")
            node=e.object;nodes.append(node)
        return tuple(nodes)
    touched=set(state["touched"])
    if source not in touched or len(touched)>reads:raise CheckpointError("invalid consulted subjects")
    frames=[]
    for j,(node,nodes,ids,i) in enumerate(state["frames"]):
        nodes=tuple(nodes);ids=tuple(ids)
        if len(ids)!=j or j>=LIMIT or walk(ids,False)!=nodes or node!=nodes[-1] or node not in touched:
            raise CheckpointError("invalid frame path")
        if type(i)!=int or not 0<=i<=len(proj.adj.get(node,())):raise CheckpointError("invalid frame offset")
        if j:
            parent,pnodes,pids,pi=frames[-1]
            if pi<1 or pids!=ids[:-1] or proj.adj[parent][pi-1].evidence_id!=ids[-1]:
                raise CheckpointError("invalid frame ancestry")
        frames.append((node,nodes,ids,i))
    proofs=set()
    for endpoint,ids in state["proofs"]:
        ids=tuple(ids);nodes=walk(ids,True)
        if nodes[-1]!=endpoint or not set(nodes[:-1])<=touched:raise CheckpointError("invalid consulted proof")
        proofs.add((endpoint,ids))
    ex.frames=frames;ex.proofs=proofs;ex.touched=touched;ex.inspected=count;ex.reads=reads
    if serialize(ex,rows,source,n,step)!=state:raise CheckpointError("noncanonical state")
    return ex,proj,deepcopy(rows)

def update(ex,proj,rows,batch,source):
    ids={r["id"] for r in rows};validate_batch(batch,len(rows),ids)
    delta=[r for _,r in batch]
    changed=proj.apply(delta)
    restart=bool(changed&ex.touched)
    if restart:
        ex=PrefixExplorer(proj.adj,source);ex.advance(CAP)
    rows.extend(deepcopy(delta))
    return ex,restart

def reject(fn):
    try:fn()
    except CheckpointError:return 1
    raise AssertionError("invalid checkpoint accepted")

def run_case(root,seed,width,regime):
    rows,source,cutoff=fixture(seed,"convergent",width);assert cutoff==CUTOFF
    rows=deepcopy(rows);n=len(rows);identity=run_id(source,rows)
    proj=SubjectProjection(rows);live=PrefixExplorer(proj.adj,source);live.advance(CAP)
    core=EvidenceCore()
    for r in rows:observe(core,r)
    state=serialize(live,rows,source,n,0)
    m=dict(cases=1,checkpoints=0,reopens=0,updates=0,reused=0,restarted=0,
           exact_packets=0,exact_proofs=0,duplicate_checks=0,negative_checks=0,
           payload_bytes=0,rebuild_rows=0,restore_ns=0,save_ns=0,forward=live.inspected,
           baseline_forward=live.inspected)
    def save(store,s):
        t=perf_counter_ns();assert store.save(s);m["save_ns"]+=perf_counter_ns()-t
        assert not store.save(s);m["duplicate_checks"]+=1
        assert store.load()==s and store.db.last_sequence()==store.db.durable_sequence()==s["cursor"]+1
        m["payload_bytes"]+=len(canonical(s));m["checkpoints"]+=1
    with StateStore(root) as store:save(store,state)
    stream=late_batches(seed,rows) if regime=="late" else batches(seed,regime,rows,source)
    for step,(batch,_) in enumerate(stream,1):
        # Reopen a closed native store and reconstruct only from its checkpoint.
        with StateStore(root) as store:
            saved=store.load();assert saved==state
            t=perf_counter_ns();restored,rproj,rrows=restore(saved,source,identity)
            m["restore_ns"]+=perf_counter_ns()-t;m["rebuild_rows"]+=len(rrows);m["reopens"]+=1
            assert restored.packet()==live.packet() and restored.frames==live.frames and restored.touched==live.touched
            if step==1:
                m["negative_checks"]+=reject(lambda:restore(saved,source,"wrong-run"))
                bad=deepcopy(saved);bad["snapshot_sha"]="0"*64
                m["negative_checks"]+=reject(lambda:restore(bad,source,identity))
                bad=deepcopy(saved);bad["next_seq"]+=1
                m["negative_checks"]+=reject(lambda:restore(bad,source,identity))
                bad=deepcopy(saved);bad["touched"]=[]
                m["negative_checks"]+=reject(lambda:restore(bad,source,identity))
                bad=deepcopy(saved);bad["reads"]+=1
                m["negative_checks"]+=reject(lambda:store.save(bad))
                assert store.load()==saved
            live,restart=update(live,proj,rows,batch,source)
            restored,restart2=update(restored,rproj,rrows,batch,source)
            assert restart==restart2
            state=serialize(live,rows,source,n,step)
            assert serialize(restored,rrows,source,n,step)==state
            save(store,state)
        for _,r in batch:observe(core,r)
        active=core.active_edges(namespace="main",epoch=CUTOFF)
        audit_projection(proj,active);audit_projection(rproj,active)
        baseline=Explorer(active,source);baseline.advance(CAP)
        assert live.packet()==baseline.packet() and live.frames==baseline.frames
        ref=reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
        audit=deepcopy(restored);audit.advance(100000)
        assert audit.packet()["complete"] and audit.proofs==ref
        m["updates"]+=1;m["exact_packets"]+=1;m["exact_proofs"]+=1
        m["restarted"]+=int(restart);m["reused"]+=int(not restart)
        m["forward"]+=live.inspected if restart else 0;m["baseline_forward"]+=baseline.inspected
    with StateStore(root) as store:
        final,_,_=restore(store.load(),source,identity);m["reopens"]+=1;m["rebuild_rows"]+=len(rows)
        assert final.packet()==live.packet() and final.touched==live.touched
    return m

def main():
    groups=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-native-prefix-") as tmp:
        for seed in SEEDS:
            for width in WIDTHS:
                for regime in REGIMES:
                    groups[regime].append(run_case(Path(tmp)/f"{seed}-{width}-{regime}",seed,width,regime))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()}
    summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==16 and a["updates"]==a["exact_packets"]==a["exact_proofs"]==192
    assert a["checkpoints"]==a["reopens"]==a["duplicate_checks"]==208
    assert a["negative_checks"]==80 and a["reused"]+a["restarted"]==192 and a["reused"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
