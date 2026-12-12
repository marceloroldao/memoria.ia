"""M9.0: continuous vs native BDR close/reopen cognitive-state parity."""
import copy
import json
from collections import deque
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import numpy as np
from bdr.atomic import Operation, DurabilityMode
from .native_checkpoint import StateStore, CheckpointError, FORMAT, HEAD, canonical, digest
from .active_uncertainty import fixture
from .regime_discovery import estimate, admission
from .regime_budget import regime_at, TRIGGER, BUDGET
from .regime_amortization import HORIZON
from .regime_context import SEQUENCES
from .regime_recurrence import signature, WINDOW, DISTANCE
from .regime_witness_reuse import matches
from .regime_trust import infer_trace, TTL
from .regime_fast_replay import fast_guard
from .regime_cross_family import FAMILIES, noise_batch

MODES=("edge","random8")
REOPEN=(12,24,36,48)

def initial(family,sequence,mode,base):
    rng=Random(base)
    h=[estimate(noise_batch(family,rng,[r]*96)).tolist() for r in "AB"]
    return dict(format=FORMAT,run_id=f"{family}:{sequence}:{mode}:{base}",cursor=0,h=h,archive=[],history=[],buffer=[],
                spent=0,expired=0,partial=0,attempts=0,admitted=0,rolling=digest(b""),direct=0,answered=0,wrong=0,n=0)

def advance(state,family,sequence,mode,base,seed):
    assert state["run_id"]==f"{family}:{sequence}:{mode}:{base}" and state["format"]==FORMAT
    j=state["cursor"]
    assert 0<=j<HORIZON
    r=SEQUENCES[sequence][j]
    h=np.array(state["h"],dtype=float)
    archive=[np.array(x,dtype=float) for x in state["archive"]]
    history=deque(((t,np.array(s,dtype=float)) for t,s in state["history"]),maxlen=WINDOW)
    buffer=[(t,np.array(s,dtype=float),values) for t,s,values in state["buffer"]]
    b,truth,hist,obs,hold,_=fixture(mode,"A",base*100+j)
    nr=Random(base*1000+j); cut=(9,15)[seed%2]
    noise=noise_batch(family,nr,[regime_at(r,k,24,cut) for k in range(24)])
    v=np.array([7*truth[i]^noise[k] for k,i in enumerate(obs)])
    sig=signature(v); f=(b,truth,hist,obs,hold,v)
    request=matches(history,j,sig) and state["spent"]+2<=BUDGET and len(archive)<3
    q,n,u,residuals,trace=infer_trace(f,h,archive,probes=(0,1) if request else ())
    mask,_,_=fast_guard(q,archive,(b,None,hist,obs,hold,v),h,trace)
    wrong=(q>=.5)!=truth[hold]
    # Scoring-only labels never enter model admission or history.
    output=dict(q=q.tolist(),mask=mask.tolist(),trace=trace,unknown=u,residuals=residuals)
    state["rolling"]=digest(canonical([state["rolling"],output]))
    state["direct"]+=n; state["answered"]+=int(mask.sum()); state["wrong"]+=int((mask&wrong).sum()); state["n"]+=len(hold)
    if u>=TRIGGER: history.append((j,sig))
    live=[]
    for t,s,values in buffer:
        if j-t>TTL: state["expired"]+=len(values)
        else: live.append((t,s,values))
    buffer=live
    if residuals:
        state["spent"]+=len(residuals)
        if len(residuals)<2: state["partial"]+=len(residuals)
        else:
            buffer.append((j,sig,residuals))
            eligible=[i for i,(_,s,_) in enumerate(buffer) if np.abs(sig-s).sum()/2<=DISTANCE]
            if len(eligible)>=4:
                chosen=eligible[:4]; group=[buffer[i] for i in chosen]
                assert group[1][0]<group[2][0]
                state["attempts"]+=1
                state["admitted"]+=int(admission(h,archive,group[0][2]+group[1][2],group[2][2]+group[3][2]))
                buffer=[x for i,x in enumerate(buffer) if i not in chosen]
    state["archive"]=[x.tolist() for x in archive]
    state["history"]=[[t,s.tolist()] for t,s in history]
    state["buffer"]=[[t,s.tolist(),values] for t,s,values in buffer]
    state["cursor"]=j+1
    assert state["spent"]<=BUDGET and state["spent"]==8*state["attempts"]+state["expired"]+state["partial"]+sum(len(x[2]) for x in buffer)
    return canonical(output)

def reject(fn):
    try: fn()
    except CheckpointError: return
    raise AssertionError("invalid state accepted")

def run():
    totals=dict(episodes=0,blocks=0,predictions_per_arm=0,checkpoints=0,reopens=0,nonempty_archive_reopens=0,
                pending_buffer_reopens=0,admitted=0,reused=0,duplicate_checks=0,conflict_checks=0,invalid_checks=0,
                native_bytes=0,write_ns=0,reopen_ns=0,provider_calls=0)
    with TemporaryDirectory(prefix="mcn-native-") as root:
        for fi,family in enumerate(FAMILIES):
            for si,sequence in enumerate(SEQUENCES):
                for mi,mode in enumerate(MODES):
                    for seed in range(2):
                        base=90000000+fi*1000000+si*100000+mi*1000+seed
                        args=(family,sequence,mode,base,seed)
                        continuous=initial(*args[:-1]); persisted=copy.deepcopy(continuous)
                        path=Path(root)/str(base)
                        store=StateStore(path)
                        try:
                            assert store.load() is None
                            t=perf_counter_ns(); assert store.save(persisted); totals["write_ns"]+=perf_counter_ns()-t
                            totals["checkpoints"]+=1
                            for j in range(HORIZON):
                                a=advance(continuous,*args); b=advance(persisted,*args)
                                assert a==b and canonical(continuous)==canonical(persisted)
                                t=perf_counter_ns(); assert store.save(persisted); totals["write_ns"]+=perf_counter_ns()-t
                                totals["checkpoints"]+=1; totals["blocks"]+=1
                                if j+1 in REOPEN:
                                    seq=store.db.last_sequence()
                                    assert not store.save(persisted) and store.db.last_sequence()==seq
                                    totals["duplicate_checks"]+=1
                                    conflict=copy.deepcopy(persisted); conflict["rolling"]="0"*64
                                    reject(lambda:store.save(conflict))
                                    assert store.db.last_sequence()==seq
                                    totals["conflict_checks"]+=1
                                    t=perf_counter_ns(); store.db.close(); del persisted
                                    store=StateStore(path); persisted=store.load()
                                    totals["reopen_ns"]+=perf_counter_ns()-t
                                    assert canonical(continuous)==canonical(persisted)
                                    totals["reopens"]+=1
                                    totals["nonempty_archive_reopens"]+=int(bool(persisted["archive"]))
                                    totals["pending_buffer_reopens"]+=int(bool(persisted["buffer"]))
                            assert store.db.last_sequence()==store.db.durable_sequence()==49
                            totals["episodes"]+=1
                            totals["predictions_per_arm"]+=continuous["n"]
                            totals["admitted"]+=continuous["admitted"]; totals["reused"]+=continuous["spent"]
                            totals["native_bytes"]+=sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
                        finally:
                            store.db.close()
        # Fail closed on a dedicated corrupted root; never touch actual user data.
        bad=Path(root)/"bad"
        with StateStore(bad) as store:
            s=initial("original","stable","edge",999)
            assert store.save(s)
            gap=copy.deepcopy(s); gap["cursor"]=2
            reject(lambda:store.save(gap)); totals["invalid_checks"]+=1
            other=copy.deepcopy(s); other["cursor"]=1; other["run_id"]="different"
            reject(lambda:store.save(other)); totals["invalid_checks"]+=1
            store.db.write_batch([Operation.put(HEAD,b"corrupt")],durability=DurabilityMode.BATCH_SYNC)
            reject(store.load); totals["invalid_checks"]+=1
        with StateStore(bad) as store:
            reject(store.load); totals["invalid_checks"]+=1
    assert totals["nonempty_archive_reopens"]>0 and totals["pending_buffer_reopens"]>0
    return totals
if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True))
