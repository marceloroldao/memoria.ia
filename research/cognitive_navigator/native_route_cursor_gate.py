"""M13.4P: persist exploration cursors in native BDR and resume in new processes."""
import copy,json,os,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from memoria_resolutiva.evidence_core import EvidenceCore
from .native_checkpoint import StateStore,FORMAT,canonical,digest,CheckpointError
from .budgeted_route_discovery_gate import Explorer,fixture,KINDS,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-native-route-cursor-v1"
MODULE="research.cognitive_navigator.native_route_cursor_gate"
BUDGETS=(0,4,16,64,256)
SEEDS=(134001,134002)
WIDTHS=(4,24)

def graph(seed,kind,width):
    rows,source,cutoff=fixture(seed,kind,width)
    core=EvidenceCore()
    for r in rows:
        core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],
            source_text=canonical(r).decode(),namespace=r["namespace"],epoch=r["epoch"])
    edges=core.active_edges(namespace="main",epoch=cutoff)
    binding=digest(canonical(dict(protocol=PROTOCOL,rows=rows,source=source,cutoff=cutoff,
        namespace="main",transit=sorted(TRANSIT),terminal=TERMINAL,limit=LIMIT)))
    return rows,source,cutoff,edges,binding

def encode(ex,step,binding):
    return dict(format=FORMAT,protocol=PROTOCOL,run_id=binding,cursor=step,
        inspected=ex.inspected,frames=[[node,list(nodes),list(ids),i] for node,nodes,ids,i in ex.frames],
        proofs=[[end,list(ids)] for end,ids in sorted(ex.proofs)])

def restore(state,edges,source,binding):
    # The store authenticates accidental corruption with canonical SHA-256;
    # it is not a security boundary against a malicious writer recomputing hashes.
    if set(state)!={"format","protocol","run_id","cursor","inspected","frames","proofs"} or state["format"]!=FORMAT or state["protocol"]!=PROTOCOL or state["run_id"]!=binding:
        raise CheckpointError("route snapshot identity mismatch")
    step=state["cursor"];count=state["inspected"]
    if type(step)!=int or not 0<=step<len(BUDGETS) or type(count)!=int or not 0<=count<=BUDGETS[step]:
        raise CheckpointError("invalid route cursor bounds")
    ex=Explorer(edges,source);byid={e.evidence_id:e for e in edges}
    def walk(ids,terminal):
        node=source;nodes=[source]
        if not 0<=len(ids)<=LIMIT or terminal and not ids:raise CheckpointError("invalid path length")
        for i,eid in enumerate(ids):
            e=byid.get(eid)
            if e is None or e.subject!=node or e.object in nodes:raise CheckpointError("invalid path continuity")
            if terminal and i==len(ids)-1:
                if e.predicate!=TERMINAL:raise CheckpointError("invalid terminal")
            elif e.predicate not in TRANSIT:raise CheckpointError("invalid transit")
            node=e.object;nodes.append(node)
        return tuple(nodes)
    frames=[]
    for j,frame in enumerate(state["frames"]):
        node,nodes,ids,i=frame;ids=tuple(ids);nodes=tuple(nodes)
        if len(ids)!=j or len(ids)>=LIMIT or walk(ids,False)!=nodes or nodes[-1]!=node or type(i)!=int or not 0<=i<=len(ex.adj[node]):
            raise CheckpointError("invalid stack frame")
        if j:
            parent,pnodes,pids,pi=frames[-1]
            if pi<1 or pids!=ids[:-1] or ex.adj[parent][pi-1].evidence_id!=ids[-1]:raise CheckpointError("invalid stack ancestry")
        frames.append((node,nodes,ids,i))
    if len(frames)>LIMIT:raise CheckpointError("stack bound exceeded")
    proofs=set()
    for endpoint,ids in state["proofs"]:
        ids=tuple(ids)
        if walk(ids,True)[-1]!=endpoint:raise CheckpointError("invalid endpoint")
        proofs.add((endpoint,ids))
    ex.frames=frames;ex.proofs=proofs;ex.inspected=count
    if encode(ex,step,binding)!=state:raise CheckpointError("noncanonical cursor")
    return ex

def worker(root,seed,kind,width,step):
    _,source,_,edges,binding=graph(seed,kind,width)
    with StateStore(root) as store:
        old=store.load()
        if step==0:
            assert old is None
            ex=Explorer(edges,source)
            ex.advance(0)
            before=0
        else:
            assert old is not None and old["cursor"]==step-1
            ex=restore(old,edges,source,binding)
            before=ex.inspected
            ex.advance(BUDGETS[step]-BUDGETS[step-1])
        new=encode(ex,step,binding)
        assert store.save(new)
        assert not store.save(new) # exact duplicate is idempotent
        assert store.load()==new and store.db.last_sequence()==store.db.durable_sequence()==step+1
    print(json.dumps(dict(pid=os.getpid(),step=step,state_sha=digest(canonical(new)),delta=ex.inspected-before),sort_keys=True),flush=True)

def reject(fn):
    try:fn()
    except CheckpointError:return 1
    raise AssertionError("invalid state was accepted")

def run():
    totals=dict(cases=0,checkpoints=0,process_starts=0,resumes=0,duplicate_checks=0,
        inspections=0,restart_inspections=0,proofs=0,serialized_bytes=0,invalid_checks=0,
        process_wall_ns=0,provider_calls=0)
    with TemporaryDirectory(prefix="mcn-route-cursor-") as tmp:
        for seed in SEEDS:
            for kind in KINDS:
                for width in WIDTHS:
                    rows,source,cutoff,edges,binding=graph(seed,kind,width)
                    ref=reference(rows,source,cutoff,TRANSIT,TERMINAL,LIMIT)
                    continuous=Explorer(edges,source);path=Path(tmp)/f"{seed}-{kind}-{width}"
                    previous=0
                    for step,b in enumerate(BUDGETS):
                        packet=continuous.advance(b-previous);previous=b
                        expected=encode(continuous,step,binding)
                        t=perf_counter_ns()
                        proc=subprocess.run([sys.executable,"-m",MODULE,"worker",str(path),str(seed),kind,str(width),str(step)],
                            check=True,capture_output=True,text=True,timeout=90)
                        totals["process_wall_ns"]+=perf_counter_ns()-t
                        ack=json.loads(proc.stdout.strip())
                        assert ack["pid"]!=os.getpid() and ack["step"]==step and ack["state_sha"]==digest(canonical(expected))
                        with StateStore(path) as store:
                            loaded=store.load();assert loaded==expected and store.db.durable_sequence()==step+1
                            restored=restore(loaded,edges,source,binding)
                            assert restored.packet()==packet and restored.frames==continuous.frames
                        assert packet["proofs"]<=ref
                        totals["checkpoints"]+=1;totals["process_starts"]+=1;totals["resumes"]+=int(step>0)
                        totals["duplicate_checks"]+=1;totals["serialized_bytes"]+=len(canonical(expected))
                        totals["inspections"]+=ack["delta"]
                        totals["restart_inspections"]+=Explorer(edges,source).advance(b)["inspected"]
                        if step==1:
                            totals["invalid_checks"]+=reject(lambda:restore(loaded,edges,source,"wrong-snapshot"))
                            bad=copy.deepcopy(loaded);bad["inspected"]=BUDGETS[step]+1
                            totals["invalid_checks"]+=reject(lambda:restore(bad,edges,source,binding))
                            bad=copy.deepcopy(loaded);bad["proofs"]=[["forged",["unknown"]]]
                            totals["invalid_checks"]+=reject(lambda:restore(bad,edges,source,binding))
                            with StateStore(path) as store:
                                bad=copy.deepcopy(loaded);bad["inspected"]=loaded["inspected"]+1
                                totals["invalid_checks"]+=reject(lambda:store.save(bad))
                                assert store.load()==loaded
                    assert packet["complete"] and packet["proofs"]==ref
                    totals["proofs"]+=len(ref);totals["cases"]+=1
    assert totals["cases"]==24 and totals["checkpoints"]==120 and totals["resumes"]==96 and totals["invalid_checks"]==96
    print(json.dumps(dict(protocol=PROTOCOL,**totals),sort_keys=True),flush=True)

if __name__=="__main__":
    if len(sys.argv)==1:run()
    elif sys.argv[1]=="worker":worker(Path(sys.argv[2]),int(sys.argv[3]),sys.argv[4],int(sys.argv[5]),int(sys.argv[6]))
    else:raise ValueError("unknown command")
