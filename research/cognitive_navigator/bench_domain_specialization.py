"""Re-induction in a new arity, independent native teacher and frozen holdout."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_compositional_synthesis import fixture,teacher,definitions,packets,LABELS
from .compositional_synthesis import SynthesisShadow
from .arity_certificate import DomainGate
from .domain_specialization import rank,specialize,compile_branch,SpecializedShadow
from .live_goal_protocol_ablation import score
from .induced_goal_procedures import encode,digest
from .atomic_snapshots import AtomicSnapshotPersistence

def experiment(root):
    source=json.loads((Path(__file__).parent/"results/M3_COMPOSITIONAL_SYNTHESIS_48788415567.json").read_text())
    rows=source["acquisition"]["observations"];parent=source["libraries"]["synthesized"];parent_bytes=encode(parent)
    archive={}
    with ExitStack() as stack:
        train=stack.enter_context(fixture(root/"train",6301,"corrente",1000,5))
        holds=[stack.enter_context(fixture(root/"hold1",5303,"pressao",1000,5)),stack.enter_context(fixture(root/"hold2",5507,"rotacao",10000,5))]
        defs=[definitions(f) for f in holds];frozen=encode(defs)
        assert digest(frozen)==source["definitions_sha"]
        excluded={rank(c["inputs"]) for ds in defs for c in ds if len(c["inputs"])==5}
        challenge=(0,2,4,1,3);assert challenge not in excluded
        t=monotonic()
        branches=[specialize(l,train["allowed"],lambda l,a:teacher(train,l,a,archive),archive,
                  excluded=excluded,challenge=challenge,budget=4) for l in LABELS]
        ms=(monotonic()-t)*1000
        lib=compile_branch(digest(parent_bytes),branches,archive)
        db=AtomicSnapshotPersistence(root/"domain",namespace="mcn-domain-specialization-v1")
        receipt=db.store_bytes(encode(lib))
        cold=AtomicSnapshotPersistence(root/"domain",namespace="mcn-domain-specialization-v1").load_bytes(receipt)
        assert cold==encode(lib)
        routers={"previous":SynthesisShadow(parent,rows,host_approved=True),
                 "gate":DomainGate(parent,rows,host_approved=True),
                 "specialized":SpecializedShadow(parent,rows,json.loads(cold),branches,archive,host_approved=True)}
        cases=[]
        for f,ds in zip(holds,defs):
            for c in ds:
                goals=[f["expected"](s) for s in c["expected"]] if c["expected"] else []
                if goals:assert score(packets(f,c["expected"]),goals)
                entry={"case":c,"n":f["n"],"arms":{}}
                for k,router in routers.items():
                    start=monotonic();y,reason=router.predict(c["label"],c["inputs"],f["allowed"])
                    actual=packets(f,y) if y else []
                    ok=score(actual,goals) if c["group"] in ("positive","shift") else not actual
                    entry["arms"][k]={"passed":ok,"wrong_nonempty":bool(actual) and not ok,"delivery":y,"reason":reason,"ms":(monotonic()-start)*1000}
                cases.append(entry)
        assert encode(defs)==frozen and encode(parent)==parent_bytes
        assert all(rank(r["inputs"]) not in excluded for b in branches for r in b["rows"])
    return {"parent_sha":digest(parent_bytes),"definitions_sha":digest(frozen),"branches":branches,"library":lib,"teacher_archive":archive,
            "cases":cases,"acquisition_ms":ms,"library_bytes":len(cold),"provider_calls":0,"parent_unchanged":True,"logical_memory_unchanged":True}
def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:r=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-domain-specialization.json");p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
    compact={k:v for k,v in r.items() if k!="teacher_archive"}
    print("MCN_DOMAIN_SPECIALIZATION_RESULT "+json.dumps(compact,separators=(",",":"),ensure_ascii=False),flush=True)
    assert not any(c["arms"]["specialized"]["wrong_nonempty"] for c in r["cases"])
    assert all(c["arms"]["specialized"]["passed"] for c in r["cases"])
    assert next(p for p in r["library"]["programs"] if p["label"]=="zeta")["state"]=="conflict"
if __name__=="__main__":main()
