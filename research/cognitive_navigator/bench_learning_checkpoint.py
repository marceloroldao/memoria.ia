"""Compare uninterrupted execution with cold subprocess replay, optionally native BDR."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import subprocess
import sys
from tempfile import TemporaryDirectory
from .learning_checkpoint import Learning, encode, state, FORMAT

CUT=637
END=960
SEEDS=24

def fixture(seed):
    rng=Random(903711+seed)
    a=[.05,.15,.35,.65,.8]; rng.shuffle(a); b=a[::-1]; c=a[2:]+a[:2]
    def sample(r):
        y=rng.randrange(2)
        return y,tuple(None if rng.random()<.1 else y^int(rng.random()<p) for p in r)
    historical=[[sample(r) for _ in range(96)] for r in (a,b)]
    rows=[sample(b if t<160 or 480<=t<640 else c) for t in range(END)]
    return historical,rows

def advance(learner,rows,start,end):
    forecasts=[]
    for t in range(start,end):
        y,b=rows[t]; forecasts.append(learner.nav.forecast(b)[0])
        if t%4==0: learner.observe(t,y,b)
    return forecasts

def storage(root):
    from .atomic_snapshots import AtomicSnapshotPersistence
    return AtomicSnapshotPersistence(root/'bdr',namespace=FORMAT)

def worker(root,seed,native):
    if native:
        raw=storage(root).load_bytes(json.loads((root/'receipt.json').read_bytes()))
    else: raw=(root/'checkpoint.json').read_bytes()
    learner=Learning.restore(raw)
    before=len(learner.nav.admissions)
    # Only suffix is supplied to resumed process, not training fixtures.
    rows=json.loads((root/'suffix.json').read_bytes())
    forecasts=advance(learner,[None]*CUT+rows,CUT,END)
    result=dict(forecasts=forecasts,final_state=sha256(encode(state(learner.nav))).hexdigest(),
                final_checkpoint=sha256(learner.dump()).hexdigest(),before=before,after=len(learner.nav.admissions))
    (root/'result.json').write_bytes(encode(result))

def run(native):
    totals=dict(episodes=SEEDS,identical_forecasts=0,identical_final_states=0,identical_final_checkpoints=0,
                episodes_with_admissions_before_restart=0,admissions_after_restart=0,rejected_tampered=0,
                backend='bdr' if native else 'file_test_only',provider_calls=0)
    with TemporaryDirectory() as temp:
        for seed in range(SEEDS):
            root=Path(temp)/str(seed); root.mkdir()
            h,rows=fixture(seed); learner=Learning(h)
            advance(learner,rows,0,CUT); raw=learner.dump()
            bad=json.loads(raw); bad['state_hash']='0'*64
            try: Learning.restore(encode(bad))
            except ValueError: totals['rejected_tampered']+=1
            else: raise AssertionError('tampered checkpoint accepted')
            if native:
                receipt=storage(root).store_bytes(raw)
                (root/'receipt.json').write_bytes(encode(receipt.as_dict()))
            else: (root/'checkpoint.json').write_bytes(raw)
            (root/'suffix.json').write_bytes(encode(rows[CUT:]))
            before=len(learner.nav.admissions)
            expected=advance(learner,rows,CUT,END)
            subprocess.run([sys.executable,'-m',__package__+'.bench_learning_checkpoint','--worker',str(root),'--seed',str(seed)]+(['--native'] if native else []),check=True)
            actual=json.loads((root/'result.json').read_bytes())
            assert actual['forecasts']==expected
            assert actual['final_state']==sha256(encode(state(learner.nav))).hexdigest()
            assert actual['final_checkpoint']==sha256(learner.dump()).hexdigest()
            assert actual['before']==before and actual['after']==len(learner.nav.admissions)
            totals['identical_forecasts']+=len(expected)
            totals['identical_final_states']+=1; totals['identical_final_checkpoints']+=1
            totals['episodes_with_admissions_before_restart']+=bool(before)
            totals['admissions_after_restart']+=actual['after']-before
    assert totals['episodes_with_admissions_before_restart']>0
    assert totals['admissions_after_restart']>0
    return totals

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--native',action='store_true'); p.add_argument('--worker',type=Path); p.add_argument('--seed',type=int)
    args=p.parse_args()
    if args.worker: worker(args.worker,args.seed,args.native)
    else: print(json.dumps(run(args.native),sort_keys=True))
