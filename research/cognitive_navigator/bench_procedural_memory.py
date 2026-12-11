"""Compile from archived live success and replay on independent renamed corpora."""
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .compact_observations import CompactObservationStore
from .atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime
from .scale_m2 import fixture,ingest,SCOPE
from .evidence_path import RefinedNavigator
from .procedural_memory import compile_validated,save_program,load_program,run_program,encode
from .pilot_m2 import score

ARCHIVE=Path(__file__).parent/"results"/"M2_AUTONOMOUS_PLAN_48721337168.json"
SEEDS=(2026121101,2026121102,2026121103)
def trained():
    data=json.loads(ARCHIVE.read_text())
    case=data["cases"][0];arm=case["modes"]["autonomous"]
    return compile_validated(case["question"],case["proposal"]["stages"],arm["result"],oracle_passed=arm["score"]["passed"])

def evaluate(program,case,root,variant="normal"):
    texts=list(case["facts"]);required=list(case["required"])
    if variant=="missing":
        texts[required[-1]]="Registro sem a propriedade requerida."
    elif variant=="conflict":
        terminal=texts[required[-1]]
        texts.append(terminal.rsplit(" ",1)[0]+" Contraditorio.")
    elif variant=="paraphrase":
        texts[required[-1]]=texts[required[-1]].replace("O código do controlador","A identificação de acesso do controlador")
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,i) for i,t in enumerate(texts)]
        rt=AtomicTrajectoryRuntime(raw,root/"traj")
        rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
        nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
        t=monotonic();out=run_program(program,case["question"],nav);elapsed=(monotonic()-t)*1000
        unchanged=before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        if variant=="normal":
            passed=score(case,ids,out,set())["passed"]
        else:
            passed=out["status"]==("conflict" if variant=="conflict" else "unresolved")
        return {"n":len(texts),"variant":variant,"result":out,"passed":passed,"elapsed_ms":elapsed,"logical_memory_unchanged":unchanged}

def main():
    assert native_bdr_available()
    program=trained()
    report={"protocol":"mcn-procedure-replay-v1","training_run":48721337168,"provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        p=AtomicSnapshotPersistence(root/"procedures",namespace="mcn-procedures-v1")
        receipt=save_program(p,program)
        restored=load_program(AtomicSnapshotPersistence(root/"procedures",namespace="mcn-procedures-v1"),receipt)
        assert encode(restored)==encode(program)
        report.update(program=restored,receipt=receipt.as_dict(),program_bytes=len(encode(restored)))
        for i,(n,seed) in enumerate(zip((100,1000,10000),SEEDS)):
            result=evaluate(restored,fixture(seed,n),root/str(i));report["cases"].append(result)
        for variant in ("missing","conflict","paraphrase"):
            result=evaluate(restored,fixture(SEEDS[0]+10,100),root/variant,variant)
            report["cases"].append(result)
    path=Path("benchmark-results/mcn-procedure-replay.json")
    path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_PROCEDURE_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert all(c["passed"] and c["logical_memory_unchanged"] for c in report["cases"])

if __name__=="__main__":main()
