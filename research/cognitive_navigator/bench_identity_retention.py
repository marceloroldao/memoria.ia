"""Matched R7 withdrawal regression, history-prefix and bounded audit."""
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
from .identity_r7 import TemporalIdentityRegistry,TemporalIdentityShadow
from .identity_retention import RetainedIdentityRegistry,RetainedIdentityShadow

def main():
    assert native_bdr_available()
    schema=abstract(json.loads(ARCHIVE.read_text())["families"][-1]["program"],SOURCE)
    c,_,label,linked=fixture(91231,10000,"direct_conflict")
    single=pair(label,"apelido",same_lineage=True,prefix="single")
    divergent=linked+[{**linked[0],"terminal":"asset-2","lineage":"new-source","evidence_id":"new-evidence"}]
    report={"protocol":"mcn-r7-retained-uncertainty-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp);reg=TemporalIdentityRegistry(root/"identity")
        states=((10,[]),(20,single),(30,linked),(40,divergent),(50,[]),(60,linked),(70,linked[:1]))
        revisions=[reg.publish(SCOPE,s,rows) for s,rows in states]
        foreign=reg.publish("foreign",999,pair(label,"foreignalias",hierarchy="foreign"))
        reg=TemporalIdentityRegistry(root/"identity")
        assert reg.history(SCOPE)==tuple(revisions)
        before_journal=reg.journal.index_path.read_bytes()
        retained=RetainedIdentityRegistry(reg)
        report["revisions"]=[r.as_dict() for r in revisions]
        with CompactObservationStore(root/"raw",compress=True) as raw:
            for k,t in enumerate(c["facts"]):ingest(raw,t,k)
            rt=AtomicTrajectoryRuntime(raw,root/"traj");rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
            routers={"previous":TemporalIdentityShadow(schema,reg),"retained":RetainedIdentityShadow(schema,reg)}
            def nav():return RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
            checks=[
              ("before_first",{"sequence":9},None,"identity_revision_unavailable"),
              ("initial_unknown",{"sequence":10},10,"bounded_entity_audit_passed_not_truth"),
              ("single_lineage",{"sequence":20},20,"identity_uncertain"),
              ("supported",{"sequence":30},30,"unclassified_entity_occurrence"),
              ("divergent",{"sequence":40},40,"identity_uncertain"),
              ("withdrawn",{"sequence":50},50,"identity_uncertain"),
              ("readmitted",{"sequence":60},60,"unclassified_entity_occurrence"),
              ("partial_withdrawal",{},70,"identity_uncertain"),
              ("historic_unknown",{"revision_id":revisions[0].revision_id},10,"bounded_entity_audit_passed_not_truth"),
              ("historic_withdrawn",{"revision_id":revisions[4].revision_id},50,"identity_uncertain"),
              ("foreign_anchor",{"revision_id":foreign.revision_id},None,"identity_revision_unavailable"),
              ("unknown_anchor",{"revision_id":"unknown"},None,"identity_revision_unavailable")]
            for name,opts,expected_seq,reason in checks:
                outcomes={}
                for k,router in routers.items():
                    n=nav();t=monotonic();out=router.propose(c["question"],n,hierarchy_id=SCOPE,**opts);ms=(monotonic()-t)*1000
                    assert len(n.audit)==out["operations"]
                    assert out.get("identity_revision",{}).get("sequence")==expected_seq
                    outcomes[k]={"result":out,"elapsed_ms":ms}
                assert outcomes["retained"]["result"]["reason"]==reason
                rev,view=retained.select(SCOPE,**opts)
                resolution=view.resolve(label) if view else None
                report["cases"].append({"kind":name,"sequence":expected_seq,"outcomes":outcomes,"resolution":resolution})
            by={x["kind"]:x for x in report["cases"]}
            for k in ("withdrawn","historic_withdrawn","partial_withdrawal"):
                assert by[k]["outcomes"]["previous"]["result"]["status"]=="hypothesis"
                assert by[k]["outcomes"]["retained"]["result"]["status"]=="unresolved"
                assert by[k]["resolution"]["retired_indications"][0]["alias"]=="apelido"
            assert by["withdrawn"]["resolution"]["retired_indications"][0]["last_observed_sequence"]==40
            assert by["partial_withdrawal"]["resolution"]["retired_indications"][0]["last_observed_sequence"]==60
            assert by["initial_unknown"]["resolution"]["retired_indications"]==[]
            assert by["historic_unknown"]["resolution"]==by["initial_unknown"]["resolution"]
            assert by["readmitted"]["resolution"]["aliases"]==["apelido"] and not by["readmitted"]["resolution"]["retired_indications"]
            n=nav();capped=RetainedIdentityShadow(schema,reg,max_history=3).propose(c["question"],n,hierarchy_id=SCOPE)
            assert capped["reason"]=="identity_history_cap" and not n.audit
            report["cap_check"]=capped;report["observations"]=len(rows)
            assert before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        assert before_journal==reg.journal.index_path.read_bytes() and reg.history(SCOPE)==tuple(revisions)
        report["logical_memory_unchanged"]=True
    path=Path("benchmark-results/mcn-identity-retention.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_RETENTION_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
