"""M13.12P: native delta checkpoint recovery before/after commit and torn copied WAL."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json,os,selectors,signal,subprocess,sys,shutil
from .native_checkpoint import canonical,digest
from .native_delta_prefix_gate import DeltaStore
from .native_prefix_stream_gate import serialize,restore,update,run_id,WIDTHS,REGIMES
from .incremental_prefix_reuse_gate import SubjectProjection,PrefixExplorer,late_batches
from .append_dependency_reuse_gate import batches,CAP,CUTOFF
from .budgeted_route_discovery_gate import fixture,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-native-delta-crash-v1"
MODULE="research.cognitive_navigator.native_delta_crash_gate"
SEED=141201
STEPS=4

def setup(width,regime):
    rows,source,cutoff=fixture(SEED,"convergent",width);assert cutoff==CUTOFF
    stream=late_batches(SEED,rows) if regime=="late" else batches(SEED,regime,rows,source)
    return rows,source,list(stream)[:STEPS]

def worker(path,width,regime,step,phase):
    initial,source,stream=setup(width,regime)
    store=DeltaStore(path)
    old=store.load();assert old is not None and old["cursor"]==step-1
    ex,proj,rows=restore(old,source,run_id(source,initial))
    ex,restarted=update(ex,proj,rows,stream[step-1][0],source)
    state=serialize(ex,rows,source,len(initial),step)
    if phase=="after":assert store.save(state)
    else:assert phase=="before"
    print(json.dumps(dict(pid=os.getpid(),phase=phase,step=step,state_sha=digest(canonical(state)),
        sequence=store.db.last_sequence(),durable=store.db.durable_sequence(),restarted=restarted,
        forward=ex.inspected if restarted else 0)),flush=True)
    while True:signal.pause()

def interrupt(path,width,regime,step,phase):
    cmd=[sys.executable,"-m",MODULE,"worker",str(path),str(width),regime,str(step),phase]
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            if not sel.select(timeout=60):raise RuntimeError("worker readiness timeout")
            line=p.stdout.readline()
        if not line:raise RuntimeError("worker exited: "+p.stderr.read())
        ack=json.loads(line)
        assert ack["pid"]==p.pid and ack["phase"]==phase and ack["step"]==step and p.poll() is None
        p.kill();assert p.wait(timeout=15)==-signal.SIGKILL
        return ack
    finally:
        if p.poll() is None:p.kill();p.wait(timeout=15)
        p.stdout.close();p.stderr.close()

def expect(store,state,source,identity):
    loaded=store.load();assert loaded==state
    assert store.db.last_sequence()==store.db.durable_sequence()==state["cursor"]+1
    ex,proj,rows=restore(loaded,source,identity)
    assert serialize(ex,rows,source,state["initial_count"],state["cursor"])==state
    return ex,proj,rows

def absent(store,step):
    assert store.db.get(store.chunk_key(step)) is None
    assert store.db.get(store.cursor_key(step)) is None

def run():
    totals=dict(cases=0,updates=0,checkpoints=0,precommit_kills=0,postcommit_kills=0,reopens=0,
        recomputes=0,duplicate_checks=0,absent_key_checks=0,proof_sets_exact=0,torn_cases=0,torn_retries=0,
        committed_forward=0,discarded_forward=0,worker_wall_ns=0,provider_calls=0)
    with TemporaryDirectory(prefix="mcn-delta-crash-") as tmp:
        root=Path(tmp)
        for width in WIDTHS:
            for regime in REGIMES:
                initial,source,stream=setup(width,regime)
                identity=run_id(source,initial);rows=deepcopy(initial)
                proj=SubjectProjection(rows);live=PrefixExplorer(proj.adj,source);live.advance(CAP)
                states=[deepcopy(serialize(live,rows,source,len(initial),0))]
                decisions=[]
                for step,(batch,_) in enumerate(stream,1):
                    live,restarted=update(live,proj,rows,batch,source)
                    decisions.append((restarted,live.inspected if restarted else 0))
                    states.append(deepcopy(serialize(live,rows,source,len(initial),step)))
                path=root/f"{width}-{regime}"
                with DeltaStore(path) as store:assert store.save(states[0])
                totals["checkpoints"]+=1
                for step in range(1,len(states)):
                    for phase in ("before","after"):
                        t=perf_counter_ns();ack=interrupt(path,width,regime,step,phase)
                        totals["worker_wall_ns"]+=perf_counter_ns()-t
                        assert ack["state_sha"]==digest(canonical(states[step]))
                        assert ack["sequence"]==ack["durable"]==step+int(phase=="after")
                        assert (ack["restarted"],ack["forward"])==decisions[step-1]
                        with DeltaStore(path) as store:
                            if phase=="before":
                                expect(store,states[step-1],source,identity);absent(store,step)
                                totals["precommit_kills"]+=1;totals["absent_key_checks"]+=2
                                totals["discarded_forward"]+=ack["forward"]
                            else:
                                ex,_,rr=expect(store,states[step],source,identity)
                                assert not store.save(states[step])
                                audit=deepcopy(ex);audit.advance(100000)
                                assert audit.packet()["complete"] and audit.proofs==reference(rr,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
                                totals["proof_sets_exact"]+=1
                                totals["postcommit_kills"]+=1;totals["duplicate_checks"]+=1
                                totals["checkpoints"]+=1;totals["recomputes"]+=1
                                totals["committed_forward"]+=ack["forward"]
                            totals["reopens"]+=1
                    totals["updates"]+=1
                totals["cases"]+=1
                if width==24 and regime in ("irrelevant","frequent","late"):
                    target=2;original=root/f"torn-source-{regime}"
                    with DeltaStore(original) as store:
                        for s in states[:target]:assert store.save(s)
                    wal=original/"atomic.bdw4";prior=wal.stat().st_size
                    with DeltaStore(original) as store:assert store.save(states[target])
                    full=wal.stat().st_size;assert full>prior+4
                    for n in (1,2,3):
                        copied=root/f"torn-{regime}-{n}"
                        shutil.copytree(original,copied)
                        with (copied/"atomic.bdw4").open("r+b") as f:
                            f.truncate(prior+(full-prior)*n//4);f.flush();os.fsync(f.fileno())
                        with DeltaStore(copied) as store:
                            ex,proj,rr=expect(store,states[target-1],source,identity)
                            absent(store,target);totals["absent_key_checks"]+=2
                            ex,_=update(ex,proj,rr,stream[target-1][0],source)
                            retry=serialize(ex,rr,source,len(initial),target)
                            assert retry==states[target] and store.save(retry)
                            expect(store,states[target],source,identity)
                            assert not store.save(retry)
                        totals["torn_cases"]+=1;totals["torn_retries"]+=1
                    with DeltaStore(original) as store:expect(store,states[target],source,identity)
    assert totals["cases"]==8 and totals["updates"]==32 and totals["checkpoints"]==40
    assert totals["precommit_kills"]==totals["postcommit_kills"]==totals["recomputes"]==totals["duplicate_checks"]==32
    assert totals["reopens"]==64 and totals["proof_sets_exact"]==32
    assert totals["torn_cases"]==totals["torn_retries"]==9 and totals["absent_key_checks"]==82
    assert totals["committed_forward"]==totals["discarded_forward"]
    print(json.dumps(dict(protocol=PROTOCOL,**totals),sort_keys=True))

if __name__=="__main__":
    if len(sys.argv)==1:run()
    elif sys.argv[1]=="worker":worker(Path(sys.argv[2]),int(sys.argv[3]),sys.argv[4],int(sys.argv[5]),sys.argv[6])
    else:raise ValueError("unknown command")
