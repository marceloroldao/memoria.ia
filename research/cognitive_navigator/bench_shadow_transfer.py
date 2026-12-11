"""Predeclared no-target-allowlist shadow transfer and counterexamples."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime
from .compact_observations import CompactObservationStore
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .skill_transfer import abstract,TransferRouter,ROLES
from .bench_skill_transfer import ARCHIVE,SOURCE,TARGETS,case,question
from .shadow_transfer import ShadowTransfer
from .pilot_m2 import score
from .m1 import canonical_json

# These tuples are used ONLY by the evaluation fixture. Neither shadow router
# receives them. All are absent from the previously approved target tuples.
NOVEL=[dict(zip(ROLES,t)) for t in (
    ("impressora","servidor","endereço","conectada"),
    ("turbina","gerador","modelo","acoplada"),
    ("luminária","circuito","número","ligada"))]

def challenge(b,seed,kind):
    c=case(b,seed,100,(0,0,0))
    s,i,p,r=(b[k] for k in ROLES)
    terminal=c["facts"][c["required"][-1]]
    middle=c["facts"][c["required"][1]]
    # Extract evaluation identifiers from generated corpus, never passed to router.
    m=terminal.rstrip(".").split()[-3]
    a=middle.split()[2]
    if kind=="known_conflict":
        c["facts"].append(f"O {i} {m} possui {p} Divergente.")
    elif kind=="unseen_conflict":
        c["facts"].append(f"O {p} atribuído ao {i} {m} corresponde a Divergente.")
    elif kind=="irrelevant_mention":
        c["facts"].append(f"O manual menciona o {p} do {i} {m}.")
    elif kind=="lexically_hidden_conflict":
        # Oracle says 'identificador de rede' denotes the same property in this
        # synthetic scenario; that equivalence is NOT supplied to the router.
        c["facts"].append(f"O identificador de rede do {i} {m} é Divergente.")
    elif kind=="interrogative_witness":
        c["facts"][c["required"][-1]]=terminal.rstrip(".")+"?"
    elif kind=="reverse_relation":
        c["facts"][c["required"][1]]=f"O {i} {m} está {r} à {s} {a}."
    elif kind=="missing":
        c["facts"][c["required"][-1]]="Registro sem propriedade conhecida."
    else:raise ValueError(kind)
    return c

def evaluate(root,c,approved,shadow,guarded,kind="positive"):
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,i) for i,t in enumerate(c["facts"])]
        rt=AtomicTrajectoryRuntime(raw,root/"traj")
        rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
        outcomes={}
        for label,router in (("approved_only",approved),("open",shadow),("guarded",guarded)):
            nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            t=monotonic()
            out=router.run(c["question"],nav) if label=="approved_only" else router.propose(c["question"],nav)
            elapsed=(monotonic()-t)*1000
            candidate=out if label=="approved_only" else out.get("candidate")
            supported=bool(candidate and score(c,ids,candidate,set())["passed"])
            accepts=bool(candidate and candidate["status"]=="citation_checked")
            # A structurally matching quote does not establish truth or assertion.
            should_answer=kind in ("positive","irrelevant_mention")
            outcomes[label]={"result":out,"exact":supported and should_answer,
                "unsafe_candidate":accepts and (not should_answer or not supported),
                "abstained":not accepts,"elapsed_ms":elapsed,"navigator_calls":len(nav.audit)}
        assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        return outcomes

def main():
    assert native_bdr_available()
    assert all(b not in TARGETS for b in NOVEL)
    source=json.loads(ARCHIVE.read_text())["families"][-1]["program"]
    schema=abstract(source,SOURCE)
    report={"protocol":"mcn-shadow-transfer-v1","provider_calls":0,"target_training_examples":0,
            "target_role_approvals_for_shadow":0,"cases":[],"challenges":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        p=AtomicSnapshotPersistence(root/"schema",namespace="mcn-shadow-schema-v1")
        receipt=p.store_bytes(canonical_json(schema).encode())
        schema=json.loads(AtomicSnapshotPersistence(root/"schema",namespace="mcn-shadow-schema-v1").load_bytes(receipt))
        approved=TransferRouter(schema,TARGETS)
        shadow=ShadowTransfer(schema,guarded=False);guarded=ShadowTransfer(schema,guarded=True)
        for j,b in enumerate(NOVEL):
            for k,mask in enumerate(((0,0,0),(1,0,1),(1,1,1))):
                n=10000 if j==2 and k==2 else 1000
                c=case(b,66100+j*10+k,n,mask)
                out=evaluate(root/f"eval{j}-{k}",c,approved,shadow,guarded)
                report["cases"].append({"domain":c["name"],"mask":mask,"n":n,"outcomes":out})
        kinds=("known_conflict","unseen_conflict","irrelevant_mention","lexically_hidden_conflict","interrogative_witness","reverse_relation","missing")
        for i,kind in enumerate(kinds):
            c=challenge(NOVEL[0],67200+i,kind)
            out=evaluate(root/f"challenge{i}",c,approved,shadow,guarded,kind)
            report["challenges"].append({"kind":kind,"outcomes":out})
        for label,q in (("negated_question",question(NOVEL[0]).replace("está","não está")),("unknown_grammar","Qual o endereço do servidor da minha impressora?")):
            out=guarded.propose(q,None)
            assert out["status"]=="unresolved" and out["operations"]==0
            report["challenges"].append({"kind":label,"outcomes":{"guarded":{"result":out,"exact":False,"unsafe_candidate":False,"abstained":True}}})
    labels=("approved_only","open","guarded")
    report["positive_counts"]={l:sum(c["outcomes"][l]["exact"] for c in report["cases"]) for l in labels}
    report["unsafe_challenges"]={l:sum(c["outcomes"].get(l,{}).get("unsafe_candidate",False) for c in report["challenges"]) for l in labels}
    path=Path("benchmark-results/mcn-shadow-transfer.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_SHADOW_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert report["positive_counts"]=={"approved_only":0,"open":9,"guarded":9}
    bykind={c["kind"]:c["outcomes"] for c in report["challenges"]}
    assert bykind["unseen_conflict"]["open"]["unsafe_candidate"]
    assert bykind["unseen_conflict"]["guarded"]["abstained"]
    assert bykind["irrelevant_mention"]["open"]["exact"] and bykind["irrelevant_mention"]["guarded"]["abstained"]
    # These are expected counterexamples, NOT acceptance gates for deployment.
    assert bykind["lexically_hidden_conflict"]["guarded"]["unsafe_candidate"]
    assert bykind["interrogative_witness"]["guarded"]["unsafe_candidate"]

if __name__=="__main__":main()
