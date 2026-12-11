"""Actual R7 history over R6 admitted identity registries, fixed text snapshot."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicTrajectoryRuntime
from .compact_observations import CompactObservationStore
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .bench_skill_transfer import ARCHIVE,SOURCE
from .bench_identity_r6 import fixture,pair
from .skill_transfer import abstract
from .identity_r7 import TemporalIdentityRegistry,TemporalIdentityShadow,ADDRESS
from .identity_r6 import IdentityView
from .epistemic_guard import EpistemicShadow

def main():
    assert native_bdr_available()
    schema=abstract(json.loads(ARCHIVE.read_text())["families"][-1]["program"],SOURCE)
    c,_,label,linked=fixture(91231,10000,"direct_conflict")
    # Host explicitly admits these successive registry snapshots.
    # A single source cannot establish identity but its indication is retained.
    single=pair(label,"apelido",same_lineage=True,prefix="single")
    divergent=linked+[{**linked[0],"terminal":"asset-2","lineage":"new-source","evidence_id":"new-evidence"}]
    report={"protocol":"mcn-r6-r7-identity-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp);reg=TemporalIdentityRegistry(root/"identity")
        revisions=[reg.publish(SCOPE,s,rows) for s,rows in ((10,[]),(20,single),(30,linked),(40,divergent),(50,[]))]
        foreign=reg.publish("foreign",999,pair(label,"apelido",hierarchy="foreign"))
        reg=TemporalIdentityRegistry(root/"identity")
        assert reg.history(SCOPE)==tuple(revisions)
        assert reg.history("foreign")== (foreign,)
        assert reg.journal.backend=="bdr"
        assert reg.journal.previous_revision(revisions[3].revision_id)==revisions[2]
        assert reg.journal.next_revision(revisions[2].revision_id)==revisions[3]
        before_journal=reg.journal.index_path.read_bytes()
        report["revisions"]=[r.as_dict() for r in revisions]
        with CompactObservationStore(root/"raw",compress=True) as raw:
            for k,t in enumerate(c["facts"]):ingest(raw,t,k)
            rt=AtomicTrajectoryRuntime(raw,root/"traj");rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
            router=TemporalIdentityShadow(schema,reg)
            def nav():return RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            queries=[
              ("before_first",{"sequence":9},None,"unresolved","identity_revision_unavailable"),
              ("empty_initial",{"sequence":10},10,"hypothesis","bounded_entity_audit_passed_not_truth"),
              ("same_lineage",{"sequence":25},20,"unresolved","identity_uncertain"),
              ("supported",{"sequence":30},30,"unresolved","unclassified_entity_occurrence"),
              ("divergent",{"sequence":49},40,"unresolved","identity_uncertain"),
              ("current_retracted",{},50,"hypothesis","bounded_entity_audit_passed_not_truth"),
              ("historic_supported",{"revision_id":revisions[2].revision_id},30,"unresolved","unclassified_entity_occurrence"),
              ("historic_single",{"revision_id":revisions[1].revision_id},20,"unresolved","identity_uncertain"),
              ("foreign_anchor",{"revision_id":foreign.revision_id},None,"unresolved","identity_revision_unavailable"),
              ("unknown_anchor",{"revision_id":"unknown"},None,"unresolved","identity_revision_unavailable")]
            for name,opts,expected_seq,status,reason in queries:
                n=nav();t=monotonic();out=router.propose(c["question"],n,hierarchy_id=SCOPE,**opts);ms=(monotonic()-t)*1000
                passed=(out["status"]==status and out["reason"]==reason and out.get("identity_revision",{}).get("sequence")==expected_seq
                        and len(n.audit)==out["operations"])
                report["cases"].append({"kind":name,"result":out,"expected_sequence":expected_seq,"passed":passed,"elapsed_ms":ms})
                assert passed
            # Compare previous same-lineage gap, using exactly the same evidence.
            previous=EpistemicShadow(schema,identity_view=IdentityView(single,SCOPE)).propose(c["question"],nav())
            assert previous["status"]=="hypothesis"
            report["previous_same_lineage"]=previous
            report["observations"]=len(rows)
            assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        assert before_journal==reg.journal.index_path.read_bytes() and reg.history(SCOPE)==tuple(revisions)
        report["logical_memory_unchanged"]=True
    path=Path("benchmark-results/mcn-r7-identity.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_R7_IDENTITY_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)

if __name__=="__main__":main()
