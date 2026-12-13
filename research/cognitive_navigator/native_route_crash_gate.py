"""M13.5P: route cursor recovery across forced process termination and copied WAL truncation."""
import json,os,selectors,signal,subprocess,sys,shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from .native_checkpoint import StateStore,canonical,digest
from .native_route_cursor_gate import graph,encode,restore,BUDGETS,WIDTHS
from .budgeted_route_discovery_gate import Explorer,KINDS
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .budgeted_route_discovery_gate import LIMIT

PROTOCOL="mcn-native-route-crash-v1"
MODULE="research.cognitive_navigator.native_route_crash_gate"
SEED=135001

def worker(path,kind,width,step,phase):
    _,source,_,edges,binding=graph(SEED,kind,width)
    store=StateStore(path)
    old=store.load()
    assert old is not None and old["cursor"]==step-1
    ex=restore(old,edges,source,binding)
    before=ex.inspected
    ex.advance(BUDGETS[step]-BUDGETS[step-1])
    state=encode(ex,step,binding)
    if phase=="after":assert store.save(state)
    else:assert phase=="before"
    print(json.dumps(dict(pid=os.getpid(),phase=phase,step=step,state_sha=digest(canonical(state)),
        sequence=store.db.last_sequence(),durable=store.db.durable_sequence(),delta=ex.inspected-before)),flush=True)
    while True:signal.pause()

def interrupt(path,kind,width,step,phase):
    cmd=[sys.executable,"-m",MODULE,"worker",str(path),kind,str(width),str(step),phase]
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(p.stdout,selectors.EVENT_READ)
            if not selector.select(timeout=60):raise RuntimeError("worker readiness timeout")
            line=p.stdout.readline()
        if not line:raise RuntimeError("worker exited before readiness: "+p.stderr.read())
        ack=json.loads(line)
        assert ack["pid"]==p.pid and ack["phase"]==phase and ack["step"]==step and p.poll() is None
        p.kill()
        assert p.wait(timeout=15)==-signal.SIGKILL
        return ack
    finally:
        if p.poll() is None:p.kill();p.wait(timeout=15)
        p.stdout.close();p.stderr.close()

def expect(store,state,edges,source,binding):
    assert store.load()==state
    assert store.db.last_sequence()==store.db.durable_sequence()==state["cursor"]+1
    return restore(state,edges,source,binding)

def run():
    totals=dict(cases=0,precommit_kills=0,postcommit_kills=0,reopens=0,recomputes=0,
        duplicate_checks=0,durable_checkpoints=0,proofs=0,inspections=0,rollback_inspections=0,
        torn_cases=0,torn_retries=0,worker_wall_ns=0,provider_calls=0)
    with TemporaryDirectory(prefix="mcn-route-crash-") as tmp:
        root=Path(tmp)
        for kind in KINDS:
            for width in WIDTHS:
                rows,source,cutoff,edges,binding=graph(SEED,kind,width)
                ref=reference(rows,source,cutoff,TRANSIT,TERMINAL,LIMIT)
                ex=Explorer(edges,source);states=[];previous=0
                for step,b in enumerate(BUDGETS):
                    ex.advance(b-previous);previous=b;states.append(encode(ex,step,binding))
                assert ex.packet()["complete"] and ex.proofs==ref
                path=root/f"{kind}-{width}"
                with StateStore(path) as store:assert store.save(states[0])
                totals["durable_checkpoints"]+=1
                for step in range(1,len(states)):
                    for phase in ("before","after"):
                        t=perf_counter_ns();ack=interrupt(path,kind,width,step,phase);totals["worker_wall_ns"]+=perf_counter_ns()-t
                        assert ack["state_sha"]==digest(canonical(states[step]))
                        assert ack["sequence"]==ack["durable"]==step+int(phase=="after")
                        assert ack["delta"]==states[step]["inspected"]-states[step-1]["inspected"]
                        with StateStore(path) as store:
                            if phase=="before":
                                expect(store,states[step-1],edges,source,binding)
                                assert store.db.get(store.key(step)) is None
                                totals["precommit_kills"]+=1
                                totals["rollback_inspections"]+=ack["delta"]
                            else:
                                expect(store,states[step],edges,source,binding)
                                assert not store.save(states[step])
                                totals["postcommit_kills"]+=1;totals["duplicate_checks"]+=1
                                totals["recomputes"]+=1;totals["durable_checkpoints"]+=1
                                totals["inspections"]+=ack["delta"]
                            totals["reopens"]+=1
                totals["cases"]+=1;totals["proofs"]+=len(ref)
                # Copy a closed scratch DB before deliberate truncation. Never
                # truncate the original or a live store. Test a final transaction
                # that actually advances search, when available.
                if width==24 and kind in ("late_ambiguity","convergent","no_solution"):
                    target=next(i for i in range(1,len(states)) if states[i]["inspected"]>states[i-1]["inspected"])
                    original=root/f"torn-source-{kind}"
                    with StateStore(original) as store:
                        for s in states[:target]:assert store.save(s)
                    wal=original/"atomic.bdw4";prior=wal.stat().st_size
                    with StateStore(original) as store:assert store.save(states[target])
                    full=wal.stat().st_size;assert full>prior+4
                    for n in (1,2,3):
                        copied=root/f"torn-{kind}-{n}"
                        shutil.copytree(original,copied)
                        with (copied/"atomic.bdw4").open("r+b") as f:
                            f.truncate(prior+(full-prior)*n//4);f.flush();os.fsync(f.fileno())
                        with StateStore(copied) as store:
                            expect(store,states[target-1],edges,source,binding)
                            assert store.db.get(store.key(target)) is None
                            restored=restore(store.load(),edges,source,binding)
                            restored.advance(BUDGETS[target]-BUDGETS[target-1])
                            retry=encode(restored,target,binding)
                            assert retry==states[target] and store.save(retry)
                            expect(store,states[target],edges,source,binding)
                            assert not store.save(retry)
                        totals["torn_cases"]+=1;totals["torn_retries"]+=1
                    with StateStore(original) as store:expect(store,states[target],edges,source,binding)
    assert totals["cases"]==12 and totals["precommit_kills"]==totals["postcommit_kills"]==48
    assert totals["reopens"]==96 and totals["durable_checkpoints"]==60 and totals["torn_cases"]==9
    print(json.dumps(dict(protocol=PROTOCOL,**totals),sort_keys=True),flush=True)

if __name__=="__main__":
    if len(sys.argv)==1:run()
    elif sys.argv[1]=="worker":worker(Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]),int(sys.argv[5]),sys.argv[6])
    else:raise ValueError("unknown command")
