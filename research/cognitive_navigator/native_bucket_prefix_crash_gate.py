"""M13.20P: crash recovery of integrated bucket projection and exact prefix."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json,os,selectors,signal,subprocess,sys,shutil
from .native_checkpoint import canonical,digest
from .native_bucket_prefix_gate import CursorStore,CURSOR,BUCKETS,goal,encode
from .native_latest_basis_gate import HEAD,BASIS,stream,WIDTHS,REGIMES
from .latest_slot_recovery_gate import Basis,core,projection
from .incremental_prefix_reuse_gate import SubjectProjection,PrefixExplorer
from .append_dependency_reuse_gate import CAP,CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-native-bucket-prefix-crash-v1"
MODULE="research.cognitive_navigator.native_bucket_prefix_crash_gate"
SEED=142001
STEPS=4

def setup(width,regime):
    source,chunks=stream(SEED,width,regime)
    chunks=chunks[:STEPS+1]
    identity=digest(canonical(dict(protocol=PROTOCOL,goal=goal(source),initial=chunks[0])))
    return source,chunks,identity

def universe(store,chunks):
    # Include future keys, so old-state equality detects partial visibility.
    return sorted({HEAD,BASIS,CURSOR}|{store.chunk_key(i) for i in range(len(chunks))}|
        {store.bucket_key(i) for i in range(BUCKETS)}|
        {store.id_key(r["id"]) for chunk in chunks for r in chunk})

def snapshot(store,keys):
    return {k:store.db.get(k) for k in keys}

def verify(store,keys,expected,source,identity,rows,step):
    assert store.db.last_sequence()==store.db.durable_sequence()==step+1
    observed=snapshot(store,keys);assert observed==expected
    assert store.archive(identity)==rows
    basis,ex=store.recover(identity,source)
    b=Basis();b.append(rows);assert basis.encode()==b.encode()
    full=core(rows);small=core(basis.rows())
    assert projection(full)==projection(small)
    assert full.conflicts(namespace="main",epoch=CUTOFF)==small.conflicts(namespace="main",epoch=CUTOFF)
    fresh=PrefixExplorer(SubjectProjection(rows).adj,source);fresh.advance(CAP)
    assert encode(ex,identity,step,len(rows),source)==encode(fresh,identity,step,len(rows),source)
    audit=deepcopy(ex);audit.advance(100000)
    assert audit.packet()["complete"] and audit.proofs==reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
    for i,r in enumerate(rows):
        val,_=store.read(store.id_key(r["id"]));assert val==dict(id=r["id"],sequence=i)
    return len(keys)

def worker(path,width,regime,step,phase):
    source,chunks,identity=setup(width,regime)
    store=CursorStore(path);assert store.meta()["step"]==step-1
    if phase=="before":
        # Intercept at the native write boundary after Python has planned every
        # key/value. No native write is invoked in this arm.
        class Boundary:
            def __init__(self,db):self.db=db
            def __getattr__(self,k):return getattr(self.db,k)
            def write_batch(self,*args,**kwargs):
                print(json.dumps(dict(pid=os.getpid(),phase=phase,step=step,sequence=self.db.last_sequence(),durable=self.db.durable_sequence(),operations=len(args[0]))),flush=True)
                while True:signal.pause()
        store.db=Boundary(store.db)
        store.append(identity,step,chunks[step],source)
        raise AssertionError("boundary returned")
    assert phase=="after" and store.append(identity,step,chunks[step],source)
    print(json.dumps(dict(pid=os.getpid(),phase=phase,step=step,sequence=store.db.last_sequence(),durable=store.db.durable_sequence(),operations=store.operations)),flush=True)
    while True:signal.pause()

def interrupt(path,width,regime,step,phase):
    p=subprocess.Popen([sys.executable,"-m",MODULE,"worker",str(path),str(width),regime,str(step),phase],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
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

def main():
    m=dict(cases=0,updates=0,checkpoints=0,precommit_kills=0,postcommit_kills=0,reopens=0,
           duplicate_checks=0,recomputes=0,torn_cases=0,torn_retries=0,exact_recoveries=0,
           key_value_checks=0,absent_new_keys=0,worker_wall_ns=0)
    with TemporaryDirectory(prefix="mcn-bucket-prefix-crash-") as tmp:
        root=Path(tmp)
        for width in WIDTHS:
            for regime in REGIMES:
                source,chunks,identity=setup(width,regime)
                control=root/f"control-{width}-{regime}";path=root/f"test-{width}-{regime}"
                states=[];histories=[];ops=[];rows=[]
                with CursorStore(control) as s:
                    keys=universe(s,chunks)
                    for step,delta in enumerate(chunks):
                        assert s.append(identity,step,delta,source)
                        rows.extend(deepcopy(delta));histories.append(deepcopy(rows))
                        states.append(snapshot(s,keys));ops.append(s.operations)
                with CursorStore(path) as s:
                    assert s.append(identity,0,chunks[0],source)
                    m["key_value_checks"]+=verify(s,keys,states[0],source,identity,histories[0],0)
                m["checkpoints"]+=1
                for step in range(1,len(chunks)):
                    for phase in ("before","after"):
                        t=perf_counter_ns();ack=interrupt(path,width,regime,step,phase);m["worker_wall_ns"]+=perf_counter_ns()-t
                        assert ack["sequence"]==ack["durable"]==step+int(phase=="after")
                        assert ack["operations"]==ops[step]
                        j=step-int(phase=="before")
                        with CursorStore(path) as s:
                            m["key_value_checks"]+=verify(s,keys,states[j],source,identity,histories[j],j)
                            if phase=="before":
                                fresh=[k for k in keys if states[j][k] is None and states[step][k] is not None]
                                assert fresh and all(s.db.get(k) is None for k in fresh)
                                m["absent_new_keys"]+=len(fresh);m["precommit_kills"]+=1
                            else:
                                assert not s.append(identity,step,chunks[step],source)
                                m["duplicate_checks"]+=1;m["recomputes"]+=1;m["postcommit_kills"]+=1;m["checkpoints"]+=1
                        m["reopens"]+=1;m["exact_recoveries"]+=1
                    m["updates"]+=1
                m["cases"]+=1
                if width==24 and regime in ("stable","historical","conflict"):
                    target=2;original=root/f"torn-source-{regime}"
                    with CursorStore(original) as s:
                        for step in range(target):assert s.append(identity,step,chunks[step],source)
                    wal=original/"atomic.bdw4";prior=wal.stat().st_size
                    with CursorStore(original) as s:assert s.append(identity,target,chunks[target],source)
                    full=wal.stat().st_size;assert full>prior+4
                    for n in (1,2,3):
                        copied=root/f"torn-{regime}-{n}";shutil.copytree(original,copied)
                        with (copied/"atomic.bdw4").open("r+b") as f:
                            f.truncate(prior+(full-prior)*n//4);f.flush();os.fsync(f.fileno())
                        with CursorStore(copied) as s:
                            m["key_value_checks"]+=verify(s,keys,states[target-1],source,identity,histories[target-1],target-1)
                            fresh=[k for k in keys if states[target-1][k] is None and states[target][k] is not None]
                            assert fresh and all(s.db.get(k) is None for k in fresh);m["absent_new_keys"]+=len(fresh)
                            assert s.append(identity,target,chunks[target],source)
                            m["key_value_checks"]+=verify(s,keys,states[target],source,identity,histories[target],target)
                            assert not s.append(identity,target,chunks[target],source)
                        m["torn_cases"]+=1;m["torn_retries"]+=1;m["exact_recoveries"]+=2
                    with CursorStore(original) as s:
                        m["key_value_checks"]+=verify(s,keys,states[target],source,identity,histories[target],target)
    assert m["cases"]==8 and m["updates"]==32 and m["checkpoints"]==40
    assert m["precommit_kills"]==m["postcommit_kills"]==m["duplicate_checks"]==m["recomputes"]==32
    assert m["reopens"]==64 and m["exact_recoveries"]==82 and m["torn_cases"]==m["torn_retries"]==9
    assert m["key_value_checks"]>0 and m["absent_new_keys"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,**m),sort_keys=True))

if __name__=="__main__":
    if len(sys.argv)==1:main()
    elif sys.argv[1]=="worker":worker(Path(sys.argv[2]),int(sys.argv[3]),sys.argv[4],int(sys.argv[5]),sys.argv[6])
    else:raise ValueError("unknown command")
