"""M9.1: independent subprocess recovery on both sides of durable commit."""
import copy
import json
import os
import selectors
import signal
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from .native_checkpoint import StateStore, canonical, digest
from .audit_native_checkpoint import initial, advance
from .regime_cross_family import FAMILIES
from .regime_context import SEQUENCES
from .regime_amortization import HORIZON

MODES=("edge","random8")
CUTS=(12,24,36,48)
MODULE="research.cognitive_navigator.audit_native_crash"

def worker(root,args,target,phase):
    # Intentionally no context manager or close before the parent kills us.
    store=StateStore(root)
    state=store.load()
    if state is None:
        state=initial(*args[:-1])
        assert store.save(state)
    assert state["cursor"]<target
    while state["cursor"]<target:
        advance(state,*args)
        if state["cursor"]==target and phase=="before":
            break
        assert store.save(state)
    print(json.dumps(dict(cursor=state["cursor"],digest=digest(canonical(state)),
                          sequence=store.db.last_sequence(),durable=store.db.durable_sequence(),
                          phase=phase,pid=os.getpid())),flush=True)
    while True:
        signal.pause()

def interrupt(root,args,target,phase):
    cmd=[sys.executable,"-m",MODULE,"worker",str(root),json.dumps(args),str(target),phase]
    start=perf_counter_ns()
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(p.stdout,selectors.EVENT_READ)
            if not selector.select(timeout=60):
                raise RuntimeError("worker readiness timeout")
            line=p.stdout.readline()
        if not line:
            raise RuntimeError("worker exited before ACK: "+p.stderr.read())
        info=json.loads(line)
        assert info["pid"]==p.pid and info["phase"]==phase and info["cursor"]==target
        assert p.poll() is None
        p.kill()
        assert p.wait(timeout=15)==-signal.SIGKILL
        return info,perf_counter_ns()-start
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=15)
        p.stdout.close()
        p.stderr.close()

def expect(store,state):
    assert canonical(store.load())==canonical(state)
    assert store.db.last_sequence()==store.db.durable_sequence()==state["cursor"]+1

def run():
    totals=dict(episodes=0,blocks=0,predictions_per_arm=0,precommit_kills=0,postcommit_kills=0,
                reopens=0,rollback_recomputes=0,idempotent_retries=0,durable_checkpoints=0,
                nonempty_archive_reopens=0,pending_buffer_reopens=0,torn_cases=0,torn_retries=0,
                subprocess_ns=0,provider_calls=0)
    with TemporaryDirectory(prefix="mcn-crash-") as root:
        for fi,family in enumerate(FAMILIES):
            for si,sequence in enumerate(SEQUENCES):
                for mi,mode in enumerate(MODES):
                    base=91000000+fi*1000000+si*100000+mi*1000
                    args=(family,sequence,mode,base,mi)
                    state=initial(*args[:-1]); snapshots=[copy.deepcopy(state)]
                    for j in range(HORIZON):
                        advance(state,*args); snapshots.append(copy.deepcopy(state))
                    path=Path(root)/str(base)
                    for target in CUTS:
                        info,ns=interrupt(path,args,target,"before")
                        totals["subprocess_ns"]+=ns
                        assert info["digest"]==digest(canonical(snapshots[target]))
                        assert info["sequence"]==info["durable"]==target
                        totals["precommit_kills"]+=1
                        with StateStore(path) as store:
                            expect(store,snapshots[target-1])
                            assert store.db.get(store.key(target)) is None
                            totals["reopens"]+=1
                            totals["nonempty_archive_reopens"]+=int(bool(snapshots[target-1]["archive"]))
                            totals["pending_buffer_reopens"]+=int(bool(snapshots[target-1]["buffer"]))
                        info,ns=interrupt(path,args,target,"after")
                        totals["subprocess_ns"]+=ns
                        assert info["digest"]==digest(canonical(snapshots[target]))
                        assert info["sequence"]==info["durable"]==target+1
                        totals["postcommit_kills"]+=1; totals["rollback_recomputes"]+=1
                        with StateStore(path) as store:
                            expect(store,snapshots[target])
                            assert not store.save(snapshots[target])
                            expect(store,snapshots[target])
                            totals["idempotent_retries"]+=1; totals["reopens"]+=1
                            totals["nonempty_archive_reopens"]+=int(bool(snapshots[target]["archive"]))
                            totals["pending_buffer_reopens"]+=int(bool(snapshots[target]["buffer"]))
                    totals["episodes"]+=1; totals["blocks"]+=HORIZON
                    totals["predictions_per_arm"]+=state["n"]; totals["durable_checkpoints"]+=HORIZON+1
        # Deliberately truncate a copy-only synthetic WAL in the final transaction.
        # Three positions in the final frame, each in a separate scratch root.
        for fi,family in enumerate(FAMILIES):
            args=(family,"recurring","edge",91900000+fi,0)
            state=initial(*args[:-1]); snapshots=[copy.deepcopy(state)]
            for j in range(24):
                advance(state,*args); snapshots.append(copy.deepcopy(state))
            for numerator,denominator in ((1,4),(1,2),(3,4)):
                path=Path(root)/f"torn-{fi}-{numerator}-{denominator}"
                with StateStore(path) as store:
                    for s in snapshots[:-1]: assert store.save(s)
                wal=path/"atomic.bdw4"; prior=wal.stat().st_size
                with StateStore(path) as store:
                    assert store.save(snapshots[-1])
                full=wal.stat().st_size
                assert full>prior+4
                with wal.open("r+b") as stream:
                    stream.truncate(prior+(full-prior)*numerator//denominator)
                    stream.flush(); os.fsync(stream.fileno())
                with StateStore(path) as store:
                    expect(store,snapshots[-2])
                    assert store.db.get(store.key(24)) is None
                    assert store.save(snapshots[-1])
                    expect(store,snapshots[-1])
                    assert not store.save(snapshots[-1])
                with StateStore(path) as store:
                    expect(store,snapshots[-1])
                totals["torn_cases"]+=1; totals["torn_retries"]+=1
    assert totals["nonempty_archive_reopens"]>0 and totals["pending_buffer_reopens"]>0
    return totals

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="worker":
        worker(Path(sys.argv[2]),tuple(json.loads(sys.argv[3])),int(sys.argv[4]),sys.argv[5])
    else:
        print(json.dumps(run(),sort_keys=True))
