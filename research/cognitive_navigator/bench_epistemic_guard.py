"""Paired replay of previous counterexamples and additional held-out controls."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .compact_observations import CompactObservationStore
from .atomic_snapshots import AtomicTrajectoryRuntime
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .skill_transfer import abstract,ROLES
from .bench_skill_transfer import ARCHIVE,SOURCE,case
from .bench_shadow_transfer import NOVEL,challenge
from .shadow_transfer import ShadowTransfer
from .epistemic_guard import EpistemicShadow
from .pilot_m2 import score

def extra_case(b,seed,kind):
    c=case(b,seed,100,(0,0,0))
    s,i,p,r=(b[k] for k in ROLES)
    terminal=c["facts"][c["required"][-1]];m=terminal.rstrip(".").split()[-3]
    if kind=="quoted":
        c["facts"][c["required"][-1]]='"'+terminal+'"'
    elif kind=="unmarked":
        c["facts"][c["required"][-1]]=terminal.rstrip(".")
    elif kind=="other_property":
        c["facts"].append(f"O peso do {i} {m} é Leve.")
    elif kind=="other_entity":
        c["facts"].append(f"O {p} do {i} Independente é Outra.")
    elif kind=="alias_hidden_conflict":
        # Evaluation oracle knows Apelido refers to m. No explicit alias link
        # or equivalence is supplied to either router: expected counterexample.
        c["facts"].append(f"O {p} do {i} Apelido é Divergente.")
    else:raise ValueError(kind)
    return c

def evaluate(root,c,routers,kind):
    should_answer=kind in ("positive","irrelevant_mention","other_property","other_entity")
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,k) for k,t in enumerate(c["facts"])]
        rt=AtomicTrajectoryRuntime(raw,root/"traj");rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
        outcomes={}
        for label,router in routers.items():
            nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            t=monotonic();out=router.propose(c["question"],nav);ms=(monotonic()-t)*1000
            candidate=out.get("candidate");accepted=out["status"]=="hypothesis"
            exact=bool(candidate and score(c,ids,candidate,set())["passed"])
            outcomes[label]={"result":out,"exact":accepted and exact and should_answer,
                "unsafe":accepted and (not should_answer or not exact),
                "false_abstention":should_answer and not accepted,"elapsed_ms":ms,"navigator_calls":len(nav.audit)}
            assert out["operations"]==len(nav.audit)
        if kind=="positive":
            nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            capped=routers["epistemic"].propose(c["question"],nav,max_audit_reads=1)
            assert capped["status"]=="unresolved" and capped["reason"]=="audit_budget"
        assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        return outcomes

def main():
    assert native_bdr_available()
    source=json.loads(ARCHIVE.read_text())["families"][-1]["program"]
    schema=abstract(source,SOURCE)
    routers={"previous_guard":ShadowTransfer(schema,guarded=True),"epistemic":EpistemicShadow(schema)}
    report={"protocol":"mcn-epistemic-guard-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        for j,b in enumerate(NOVEL):
            for k,mask in enumerate(((0,0,0),(1,0,1),(1,1,1))):
                n=10000 if j==2 and k==2 else 1000
                # Same previous corpus for matched regression.
                c=case(b,66100+j*10+k,n,mask)
                report["cases"].append({"kind":"positive","domain":c["name"],"n":n,"mask":mask,
                    "outcomes":evaluate(root/f"pos{j}-{k}",c,routers,"positive")})
        for k,kind in enumerate(("known_conflict","unseen_conflict","irrelevant_mention","lexically_hidden_conflict","interrogative_witness","reverse_relation","missing")):
            c=challenge(NOVEL[0],67200+k,kind)
            report["cases"].append({"kind":kind,"n":len(c["facts"]),"outcomes":evaluate(root/f"old{k}",c,routers,kind)})
        for k,kind in enumerate(("quoted","unmarked","other_property","other_entity","alias_hidden_conflict")):
            c=extra_case(NOVEL[1],78100+k,kind)
            report["cases"].append({"kind":kind,"n":len(c["facts"]),"outcomes":evaluate(root/f"new{k}",c,routers,kind)})
    report["totals"]={label:{metric:sum(c["outcomes"][label][metric] for c in report["cases"]) for metric in ("exact","unsafe","false_abstention")} for label in routers}
    path=Path("benchmark-results/mcn-epistemic-guard.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_EPISTEMIC_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    bykind={c["kind"]:c["outcomes"] for c in report["cases"]}
    assert all(c["outcomes"]["epistemic"]["exact"] for c in report["cases"] if c["kind"]=="positive")
    assert all(not bykind[k]["epistemic"]["unsafe"] for k in ("lexically_hidden_conflict","interrogative_witness","quoted","unmarked"))
    assert bykind["other_entity"]["epistemic"]["exact"]
    assert bykind["other_property"]["epistemic"]["false_abstention"]
    assert bykind["alias_hidden_conflict"]["epistemic"]["unsafe"] # explicit limit, not production gate

if __name__=="__main__":main()
