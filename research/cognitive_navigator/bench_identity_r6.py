"""Native BDR R6 identity audit: direct aliases, revision, scope and limits."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime
from .compact_observations import CompactObservationStore
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .bench_skill_transfer import ARCHIVE,SOURCE,case
from .bench_shadow_transfer import NOVEL
from .skill_transfer import abstract
from .epistemic_guard import EpistemicShadow
from .identity_r6 import IdentityView,save_registry,load_registry,canonical_records
from .pilot_m2 import score

def pair(a,b,*,context="asset-register",hierarchy=SCOPE,terminal="asset-1",prefix="e",same_lineage=False,count=4):
    return [{"hierarchy":hierarchy,"context":context,"label":label,"terminal":terminal,
             "lineage":"same" if same_lineage else prefix+"-source-"+str(i),"evidence_id":prefix+"-"+str(i)}
            for i,label in enumerate((a,b,a,b)[:count])]

def fixture(seed,n,kind):
    b=NOVEL[0];c=case(b,seed,n,(0,0,0))
    m=c["facts"][c["required"][-1]].rstrip(".").split()[-3].casefold()
    a="apelido";other="codinome";p=b["property"];i=b["intermediate"]
    linked=pair(m,a)
    if kind in ("direct_conflict","missing_identity","foreign_identity","single_lineage","candidate","revoked","minority_divergence"):
        c["facts"].append(f"O {p} do {i} {a} é Divergente.")
    elif kind=="transitive_only":
        c["facts"].append(f"O {p} do {i} {other} é Divergente.")
    elif kind=="benign_alias":
        c["facts"].append(f"O peso do {i} {a} é Leve.")
    elif kind!="direct_no_extra":raise ValueError(kind)
    records=linked
    if kind=="missing_identity":records=[]
    elif kind=="foreign_identity":records=pair(m,a,hierarchy="foreign")
    elif kind=="single_lineage":records=pair(m,a,same_lineage=True)
    elif kind=="candidate":records=pair(m,a,count=2)
    elif kind=="revoked":
        records=linked+pair(m,a,terminal="asset-2",prefix="revision")[:1]+[
          {**x,"terminal":"asset-3"} for x in pair(m,a,terminal="asset-2",prefix="revision")[1:]]
    elif kind=="minority_divergence":
        records=linked+[{**linked[0],"terminal":"asset-2","lineage":"new-source","evidence_id":"new-evidence"}]
    elif kind=="transitive_only":records=linked+pair(a,other,context="other-register",terminal="asset-4",prefix="other")
    return c,records,m,linked

def evaluate(root,schema,kind,n,seed):
    c,records,m,linked=fixture(seed,n,kind)
    p=AtomicSnapshotPersistence(root/"identity",namespace="mcn-r6-identity-v1")
    # Preserve prior supported state and new revision as immutable receipts.
    old=save_registry(p,linked) if kind in ("revoked","minority_divergence") else None
    receipt=save_registry(p,records)
    fresh=AtomicSnapshotPersistence(root/"identity",namespace="mcn-r6-identity-v1")
    loaded=load_registry(fresh,receipt)
    assert loaded==canonical_records(records)
    view=IdentityView(loaded,SCOPE)
    if old:
        previous=IdentityView(load_registry(fresh,old),SCOPE)
        assert previous.resolve(m)["aliases"]==["apelido"]
        assert view.resolve(m)["uncertain"]==["apelido"] and view.resolve(m)["aliases"]==[]
    resolution=view.resolve(m)
    outcomes={}
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,k) for k,t in enumerate(c["facts"])]
        rt=AtomicTrajectoryRuntime(raw,root/"traj")
        rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
        for label,router in (("exact_only",EpistemicShadow(schema)),("r6",EpistemicShadow(schema,identity_view=view))):
            nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            t=monotonic();out=router.propose(c["question"],nav);ms=(monotonic()-t)*1000
            candidate=out.get("candidate");accepted=out["status"]=="hypothesis"
            # Only direct no-extra, unrelated foreign alias and benign alias
            # have an answerable oracle. Missing evidence/one lineage/transitive
            # are deliberately hidden-identity counterexamples, not inferable.
            answerable=kind in ("direct_no_extra","foreign_identity","benign_alias")
            exact=bool(candidate and score(c,ids,candidate,set())["passed"])
            outcomes[label]={"result":out,"exact":accepted and exact and answerable,
                "unsafe":accepted and (not answerable or not exact),"false_abstention":answerable and not accepted,"ms":ms}
            assert out["operations"]==len(nav.audit)
        assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
    assert load_registry(fresh,receipt)==loaded
    return {"kind":kind,"n":len(c["facts"]),"resolution":resolution,"outcomes":outcomes,"receipt":receipt.as_dict(),
            "prior_receipt":old.as_dict() if old else None}

def main():
    assert native_bdr_available()
    schema=abstract(json.loads(ARCHIVE.read_text())["families"][-1]["program"],SOURCE)
    kinds=("direct_conflict","direct_no_extra","missing_identity","foreign_identity","single_lineage","candidate","revoked","minority_divergence","transitive_only","benign_alias")
    report={"protocol":"mcn-r6-identity-audit-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for j,kind in enumerate(kinds):
            report["cases"].append(evaluate(Path(tmp)/kind,schema,kind,10000 if kind=="direct_conflict" else 100,89100+j))
    report["totals"]={l:{m:sum(c["outcomes"][l][m] for c in report["cases"]) for m in ("exact","unsafe","false_abstention")} for l in ("exact_only","r6")}
    p=Path("benchmark-results/mcn-r6-identity.json");p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_R6_IDENTITY_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    by={c["kind"]:c for c in report["cases"]}
    for kind in ("direct_conflict","candidate","revoked","minority_divergence"):
        assert by[kind]["outcomes"]["r6"]["result"]["status"]=="unresolved"
    for kind in ("direct_no_extra","foreign_identity"):assert by[kind]["outcomes"]["r6"]["exact"]
    for kind in ("missing_identity","single_lineage","transitive_only"):assert by[kind]["outcomes"]["r6"]["unsafe"]
    assert by["benign_alias"]["outcomes"]["r6"]["false_abstention"]
    assert by["transitive_only"]["resolution"]["aliases"]==["apelido"]
    assert by["foreign_identity"]["resolution"]["aliases"]==[]
if __name__=="__main__":main()
