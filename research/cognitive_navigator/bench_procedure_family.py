"""Predeclared same-domain compositional coverage experiment; no LLM."""
import itertools
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_procedural_memory import trained
from .compact_observations import CompactObservationStore
from .atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime
from .scale_m2 import fixture,ingest,SCOPE
from .evidence_path import RefinedNavigator,EvidenceContract
from .procedural_memory import compile_validated
from .procedure_family import merge,replay,save_family,load_family,encode_family
from .pilot_m2 import score

TRAIN=((0,0,0),(1,1,0),(0,0,1))
MASKS=tuple(itertools.product((0,1),repeat=3))
STAGES=["minha antena","antena conectada","controlador código"]

def variant(seed,n,mask,negative=None):
    c=fixture(seed,n);facts=list(c["facts"])
    a,b,v=[facts[i].rstrip(".").split()[-1] for i in c["required"]]
    alternatives=(f"A identificação da minha antena é {a}.",
                  f"Ao controlador {b} está conectada a antena {a}.",
                  f"O controlador {b} possui código {v}.")
    for i,bit in enumerate(mask):
        if bit:facts[c["required"][i]]=alternatives[i]
    if negative=="missing":facts[c["required"][-1]]="Registro sem código conhecido."
    if negative=="conflict":facts.append(f"O controlador {b} possui código Divergente.")
    if negative=="unseen":facts[c["required"][-1]]=f"O código atribuído ao controlador {b} corresponde a {v}."
    if negative=="wrong_entity":facts[c["required"][-1]]="O controlador Outro possui código Divergente."
    if negative=="negation":facts[c["required"][-1]]=f"O controlador {b} não possui código {v}."
    c["facts"]=facts
    return c

def memory(root,case,raw):
    ids=[ingest(raw,t,i) for i,t in enumerate(case["facts"])]
    rt=AtomicTrajectoryRuntime(raw,root/"traj")
    return ids,rt,raw.ordered_from(0)

def learn(root,case,supervised_bridges):
    """Synthetic supervised experience; oracle selects the reference witnesses,
    then actual navigator verifies them. No claim of autonomous discovery."""
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids,rt,rows=memory(root,case,raw)
        nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
        tids={t.observation_id:t.trajectory_id for t in rt.index.snapshot()}
        citations=[]
        for i in case["required"]:
            w=nav.witnesses(tids[ids[i]])
            assert w["status"]=="observed" and w["source_text"]==case["facts"][i]
            citations.append({"observation_id":w["observation_id"],"quote":w["source_text"]})
        contract=EvidenceContract(nav,case["question"],STAGES)
        verification=contract.verify(case["expected"],citations,{c["observation_id"]:c["quote"] for c in citations})
        # The training oracle independently labels entity bridges; do not infer
        # which rare token is an entity when the structural gate is ambiguous.
        assert verification["passed"] and len(supervised_bridges)==len(verification["bridges"])
        assert all(token.casefold() in candidates for token,candidates in zip(supervised_bridges,verification["bridges"]))
        verification={**verification,"candidate_bridges":verification["bridges"],"bridges":[[token.casefold()] for token in supervised_bridges]}
        result={"status":"citation_checked","answer":case["expected"],"citations":citations,"metrics":{"evidence_path":verification}}
        assert score(case,ids,result,set())["passed"] and verification["passed"]
        return compile_validated(case["question"],STAGES,result,oracle_passed=True)

def evaluate(root,case,families,negative=None):
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids,rt,rows=memory(root,case,raw)
        before=rt.snapshot_bytes();seq=raw.last_sequence
        outcomes=[]
        for f in families:
            nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            t=monotonic();out=replay(f,case["question"],nav);elapsed=(monotonic()-t)*1000
            correct=score(case,ids,out,set())["passed"] if not negative else out["status"]==("conflict" if negative=="conflict" else "unresolved")
            outcomes.append({"result":out,"correct":correct,"elapsed_ms":elapsed,
                             "wrong_accepted":out["status"]=="citation_checked" and not correct})
        assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        return outcomes

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-procedure-family-v1","provider_calls":0,"training_masks":TRAIN,"cases":[],"negative":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp);programs=[trained()]
        for i,mask in enumerate(TRAIN[1:]):
            seed=73100+i
            canonical=fixture(seed,100)
            bridges=[canonical["facts"][j].rstrip(".").split()[-1] for j in canonical["required"][:2]]
            programs.append(learn(root/("train"+str(i)),variant(seed,100,mask),bridges))
        families=[];p=AtomicSnapshotPersistence(root/"families",namespace="mcn-procedure-families-v1")
        for i in range(1,4):
            f=merge(programs[:i]);receipt=save_family(p,f)
            loaded=load_family(AtomicSnapshotPersistence(root/"families",namespace="mcn-procedure-families-v1"),receipt)
            assert encode_family(loaded)==encode_family(f)
            families.append(loaded)
        report["families"]=[{"program":f,"bytes":len(encode_family(f)),"alternatives":[len(a) for a in f["alternatives"]]} for f in families]
        for i,mask in enumerate(MASKS):
            # Holdout identifiers, permutations, and combinations; never used in training.
            n=10000 if mask==(1,1,1) else 1000
            outcomes=evaluate(root/("eval"+str(i)),variant(83100+i,n,mask),families)
            report["cases"].append({"mask":mask,"n":n,"unseen_combination":mask not in TRAIN,"outcomes":outcomes})
        for i,neg in enumerate(("missing","conflict","unseen","wrong_entity","negation")):
            # For conflict use original terminal plus alternative: cross-template disagreement.
            mask=(0,0,0) if neg=="conflict" else (1,1,1)
            outcomes=evaluate(root/("negative"+str(i)),variant(93100+i,100,mask,neg),[families[-1]],neg)
            report["negative"].append({"variant":neg,"outcome":outcomes[0]})
        report["curve"]=[{"examples":j+1,"correct":sum(c["outcomes"][j]["correct"] for c in report["cases"]),
                          "wrong_accepted":sum(c["outcomes"][j]["wrong_accepted"] for c in report["cases"])} for j in range(3)]
    path=Path("benchmark-results/mcn-procedure-family.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_FAMILY_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert [c["correct"] for c in report["curve"]]==[1,4,8]
    assert not any(c["wrong_accepted"] for c in report["curve"])
    assert all(c["outcome"]["correct"] for c in report["negative"])

if __name__=="__main__":main()
