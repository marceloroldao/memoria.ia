"""Native context learning with same-label counterexamples and held-out ranks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_compositional_synthesis import fixture,packets
from .compositional_synthesis import grammar,execute
from .context_partition import acquire,ContextShadow,compile_context,rank
from .live_goal_protocol_ablation import score
from .induced_goal_procedures import encode,digest
from .atomic_snapshots import AtomicSnapshotPersistence

LABELS=("kappa","lambda","mu","nu")
def oracle(l,a):
    # Host teacher independently specifies behavior; no predicate identifiers
    # or labels of change conditions given to learner.
    if l=="kappa":rev=len(a)==5
    elif l=="lambda":rev=a[0]>a[-1]
    elif l=="mu":rev=len(a)==5 and a[0]>a[-1]
    elif l=="nu":rev=False
    else:raise ValueError("unknown label")
    return sorted(a,reverse=rev)
def teach(f,l,a,archive,override=None):
    y=oracle(l,a) if override is None else override
    p=packets(f,y);goals=[f["expected"](s) for s in y];assert score(p,goals)
    s={"label":l,"inputs":a,"packets":p,"goals":goals};h=digest(encode(s));archive[h]=s
    return {"label":l,"inputs":a,"output":y,"origin":h}
RANK_HOLD=((1,0,2),(2,0,1),(1,3,0,2),(2,0,3,1),(1,4,0,2,3),(3,0,4,2,1),(2,4,3,0,1),(0,3,4,1,2))
CHALLENGE=(2,0,4,1,3)
def definitions(f):
    a=f["allowed"]
    return [{"label":l,"inputs":[a[i] for i in q],"group":"positive","expected":oracle(l,[a[i] for i in q])}
            for l in LABELS for q in RANK_HOLD]+[
            {"label":"kappa","inputs":[a[0],a[0],a[1]],"group":"negative","expected":None},
            {"label":"lambda","inputs":[a[0],a[1]],"group":"negative","expected":None},
            {"label":"mu","inputs":[a[0],a[1],a[-1]+1],"group":"negative","expected":None}]
def experiment(root):
    archive={};runs={}
    with ExitStack() as stack:
        train=stack.enter_context(fixture(root/"train",7101,"vazao",1000,5))
        holds=[stack.enter_context(fixture(root/"hold1",7303,"corrente",1000,5)),stack.enter_context(fixture(root/"hold2",7507,"pressao",10000,5))]
        defs=[definitions(f) for f in holds];frozen=encode(defs)
        start=monotonic()
        for l in LABELS:runs[l]=acquire(l,train["allowed"],lambda l,a:teach(train,l,a,archive),archive,set(RANK_HOLD),CHALLENGE)
        ms=(monotonic()-start)*1000
        # Two same-observable-rank examples with mutually contradictory outputs
        # (unobserved context); cannot be explained by this predicate language.
        a=train["allowed"][:3]
        hidden=[teach(train,"nu",a,archive,sorted(a)),teach(train,"nu",a,archive,sorted(a,reverse=True))]
        hidden_program=compile_context(hidden,archive)
        assert hidden_program["state"]=="conflict"
        library={l:r["program"] for l,r in runs.items()}
        db=AtomicSnapshotPersistence(root/"contexts",namespace="mcn-context-partition-v1")
        receipt=db.store_bytes(encode(library));cold=AtomicSnapshotPersistence(root/"contexts",namespace="mcn-context-partition-v1").load_bytes(receipt)
        assert cold==encode(library)
        for l,p in json.loads(cold).items():runs[l]["program"]=p
        routers={l:ContextShadow(r,archive,host_approved=True) for l,r in runs.items()}
        global_h={l:[p for p in grammar() if all(execute(p,r["inputs"])==r["output"] for r in run["rows"])] for l,run in runs.items()}
        cases=[]
        for f,ds in zip(holds,defs):
            for c in ds:
                l,a=c["label"],c["inputs"];y=c["expected"];goals=[f["expected"](s) for s in y] if y else []
                if goals:assert score(packets(f,y),goals)
                valid=len(a) in (3,4,5) and len(set(a))==len(a) and set(a)<=set(f["allowed"])
                candidates={}
                if valid:
                    h=global_h[l];ys={tuple(execute(p,a)) for p in h}
                    candidates["global"]=list(next(iter(ys))) if len(ys)==1 and next(iter(ys)) else None
                    lookup={rank(r["inputs"]):rank(r["output"]) if len(r["output"])==len(r["inputs"]) else None for r in runs[l]["rows"]}
                    q=lookup.get(rank(a));candidates["exception"]=[sorted(a)[i] for i in q] if q is not None else sorted(a)
                    # Same training observations, forced arity partition.
                    by=[r for r in runs[l]["rows"] if len(r["inputs"])==len(a)]
                    hh=[p for p in grammar() if all(execute(p,r["inputs"])==r["output"] for r in by)] if by else []
                    yy={tuple(execute(p,a)) for p in hh}
                    candidates["arity"]=list(next(iter(yy))) if len(yy)==1 and next(iter(yy)) else None
                    candidates["inferred"]=routers[l].predict(a,f["allowed"])
                else:candidates={k:None for k in ("global","exception","arity","inferred")}
                arms={}
                for k,pred in candidates.items():
                    actual=packets(f,pred) if pred else []
                    ok=score(actual,goals) if goals else not actual
                    arms[k]={"correct":ok,"wrong_nonempty":bool(actual) and not ok,"delivery":pred}
                cases.append({"case":c,"n":f["n"],"arms":arms})
        assert encode(defs)==frozen
        assert all(rank(r["inputs"]) not in RANK_HOLD for run in runs.values() for r in run["rows"])
    return {"definitions_sha":digest(frozen),"runs":runs,"cases":cases,"teacher_archive":archive,"hidden_conflict":hidden_program,
            "library_bytes":len(cold),"acquisition_ms":ms,"provider_calls":0,"logical_memory_unchanged":True}
def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:r=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-context-partition.json");p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
    print("MCN_CONTEXT_PARTITION_RESULT "+json.dumps({k:v for k,v in r.items() if k!="teacher_archive"},separators=(",",":"),ensure_ascii=False),flush=True)
    assert not any(c["arms"]["inferred"]["wrong_nonempty"] for c in r["cases"])
    assert all(c["arms"]["inferred"]["correct"] for c in r["cases"])
if __name__=="__main__":main()
