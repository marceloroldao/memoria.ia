"""Predeclared controlled lexical-role transfer test; independent target fixtures."""
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime
from .compact_observations import CompactObservationStore
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .skill_library import build_library,SkillRouter
from .skill_transfer import abstract,instantiate,TransferRouter,ROLES
from .pilot_m2 import score
from .m1 import canonical_json

ARCHIVE=Path(__file__).parent/"results"/"M2_PROCEDURE_FAMILY_48722837993.json"
SOURCE=dict(zip(ROLES,("antena","controlador","código","conectada")))
# Approved vocabulary only; no target examples, IDs, answer or complete plan.
TARGETS=[dict(zip(ROLES,t)) for t in (("bomba","motor","número","ligada"),("câmera","gravador","modelo","associada"),("sonda","módulo","serial","acoplada"))]
def question(b):
    return f"Qual é o {b['property']} do {b['intermediate']} ao qual minha {b['subject']} está {b['relation']}? Responda somente o {b['property']}."
def case(b,seed,n,mask,negative=None):
    # Independent fixture implementation; no call to instantiate or source templates.
    rng=random.Random(seed);a,m,v=["Id"+format(rng.getrandbits(48),"012x") for _ in range(3)]
    s,i,p,r=(b[k] for k in ROLES)
    first=f"A identificação da minha {s} é {a}." if mask[0] else f"Minha {s} tem identificação {a}."
    second=f"Ao {i} {m} está {r} a {s} {a}." if mask[1] else f"A {s} {a} está {r} ao {i} {m}."
    third=f"O {i} {m} possui {p} {v}." if mask[2] else f"O {p} do {i} {m} é {v}."
    facts=[first,second,third]
    if negative=="missing":facts[2]="Registro sem propriedade conhecida."
    if negative=="negation":facts[2]=f"O {i} {m} não possui {p} {v}."
    noise=[f"A {s} Aux{k} está {r} ao {i} Mod{k}." for k in range(6)]
    noise += [f"O {p} do {i} Mod{k} é Val{k}." for k in range(6)]
    if negative=="conflict":noise.append(f"O {i} {m} possui {p} Divergente.")
    noise += [f"Registro Item{k} contém referência Lote{k}." for k in range(n-len(facts)-len(noise))]
    texts=facts+noise;rng.shuffle(texts)
    return {"name":s,"facts":texts,"required":[texts.index(t) for t in facts],"question":question(b),
            "expected":v,"status":"answered"}

def evaluate(root,c,routers,negative=None):
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,k) for k,t in enumerate(c["facts"])]
        rt=AtomicTrajectoryRuntime(raw,root/"traj")
        rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
        outcomes={}
        for label,router in routers.items():
            nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            t=monotonic();out=router.run(c["question"],nav);ms=(monotonic()-t)*1000
            correct=(out["status"]==("conflict" if negative=="conflict" else "unresolved")) if negative else score(c,ids,out,set())["passed"]
            outcomes[label]={"result":out,"correct":correct,"elapsed_ms":ms,"navigator_calls":len(nav.audit)}
        assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        return outcomes

def main():
    assert native_bdr_available()
    archive=json.loads(ARCHIVE.read_text());source=archive["families"][-1]["program"]
    single=archive["families"][0]["program"]
    schema=abstract(source,SOURCE)
    assert instantiate(schema,SOURCE)==source
    report={"protocol":"mcn-role-transfer-v1","provider_calls":0,"target_training_examples":0,"cases":[],"negative":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp);p=AtomicSnapshotPersistence(root/"schema",namespace="mcn-transfer-v1")
        encoded=canonical_json(schema).encode();receipt=p.store_bytes(encoded)
        restored=json.loads(AtomicSnapshotPersistence(root/"schema",namespace="mcn-transfer-v1").load_bytes(receipt))
        assert canonical_json(restored).encode()==encoded
        routers={"no_transfer":SkillRouter(build_library([(source,[],"archived source family")])),
                 "single_template":TransferRouter(abstract(single,SOURCE),TARGETS),
                 "family_transfer":TransferRouter(restored,TARGETS)}
        report.update(schema_bytes=len(encoded),receipt=receipt.as_dict(),schema=restored)
        for j,b in enumerate(TARGETS):
            for k,mask in enumerate(((0,0,0),(1,0,1),(1,1,1))):
                n=10000 if j==2 and k==2 else 1000
                c=case(b,47100+j*10+k,n,mask)
                out=evaluate(root/f"eval{j}-{k}",c,routers)
                report["cases"].append({"domain":c["name"],"mask":mask,"n":n,"outcomes":out})
        for k,negative in enumerate(("missing","conflict","negation")):
            c=case(TARGETS[0],48200+k,100,(0,0,0),negative)
            out=evaluate(root/f"neg{k}",c,{"family_transfer":routers["family_transfer"]},negative)
            report["negative"].append({"kind":negative,"outcome":out["family_transfer"]})
        unknown=dict(zip(ROLES,("válvula","tanque","preço","ligada")))
        for label,q in (("unapproved",question(unknown)),("repeated_property_mismatch",question(TARGETS[0]).rsplit("número",1)[0]+"peso."),
                        ("negated_question",question(TARGETS[0]).replace("está","não está"))):
            out=routers["family_transfer"].run(q,None)
            report["negative"].append({"kind":label,"outcome":{"result":out,"correct":out["status"]=="unresolved" and out["operations"]==0}})
    report["counts"]={label:sum(c["outcomes"][label]["correct"] for c in report["cases"]) for label in routers}
    path=Path("benchmark-results/mcn-role-transfer.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_TRANSFER_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert report["counts"]=={"no_transfer":0,"single_template":3,"family_transfer":9}
    assert all(c["outcome"]["correct"] for c in report["negative"])
    assert all(o["result"]["status"]!="citation_checked" or o["correct"] for c in report["cases"] for o in c["outcomes"].values())

if __name__=="__main__":main()
