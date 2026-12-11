"""Paired raw-bound typed inference and provenance counterexamples."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.structural_text_recall import structural_text_symbol,TEXT_ADAPTER_FORMAT
from memoria_resolutiva.textual import tokenize
from .compact_observations import CompactObservationStore
from .scale_m2 import SCOPE
from .identity_r7 import TemporalIdentityRegistry
from .bench_identity_r6 import pair
from .property_r8 import PropertyRegistry,PropertyInference
from .property_witnesses import BoundPropertyInference

def append(raw,text,seq,source,scope=SCOPE):
    data=text.encode()
    e,_=raw.append({"version":1,"source_id":source,"sequence":seq,"byte_offset":0,
         "byte_length":len(data),"trail":[structural_text_symbol(t) for t in tokenize(text)],
         "relation_ids":[],"signature":hashlib.blake2b(data,digest_size=8).hexdigest(),"resolution":1},
         provenance={"hierarchy_id":scope,"adapter":TEXT_ADAPTER_FORMAT,"source_text":text,"source_kind":"synthetic"})
    return e["observation_id"]

def record(raw,entity,prop,value,seq,source,*,text=None,scope=SCOPE):
    oid=append(raw,text or f"O {prop} de {entity} é {value}.",seq,source,scope)
    return {"hierarchy":SCOPE,"entity":entity,"property":prop,"value":value,"lineage":source,"evidence_id":oid}

def scenario(root,kind,n,*,compare_cached=False):
    identity=TemporalIdentityRegistry(root/"identity");props=PropertyRegistry(root/"props")
    identity.publish(SCOPE,0,pair("alpha","beta"))
    identity.publish("foreign",0,pair("alpha","foreignalias",hierarchy="foreign"))
    with CompactObservationStore(root/"raw",compress=True) as raw:
        a=record(raw,"alpha","codigo","azul",5,"a")
        rows=[a];cutoffs=[(10,"hypothesis","azul",None)]
        if kind=="other_property":rows.append(record(raw,"alpha","peso","leve",6,"b"))
        elif kind=="alias_agreement":rows.append(record(raw,"beta","codigo","azul",6,"b"))
        elif kind=="alias_conflict":
            rows.extend([record(raw,"alpha","codigo","azul",6,"b"),record(raw,"beta","codigo","verde",7,"c")])
            cutoffs=[(10,"conflict",None,None)]
        elif kind=="untyped_conflict":
            append(raw,"O codigo de beta é verde.",6,"b")
            cutoffs=[(10,"unresolved",None,"unclassified_entity_occurrence")]
        elif kind=="untyped_other_property":
            append(raw,"O peso de alpha é leve.",6,"b")
            cutoffs=[(10,"unresolved",None,"unclassified_entity_occurrence")]
        elif kind=="wrong_value":
            rows[0]={**a,"value":"verde"};cutoffs=[(10,"unresolved",None,"typed_witness_mismatch")]
        elif kind=="wrong_lineage":
            rows[0]={**a,"lineage":"fabricated"};cutoffs=[(10,"unresolved",None,"typed_witness_mismatch")]
        elif kind=="wrong_property":
            rows[0]={**a,"property":"peso"};cutoffs=[(10,"unresolved",None,"typed_witness_mismatch")]
        elif kind=="wrong_entity":
            rows[0]={**a,"entity":"other"};cutoffs=[(10,"unresolved",None,"typed_witness_mismatch")]
        elif kind=="missing_observation":
            rows.append({**a,"evidence_id":"missing-id"});cutoffs=[(10,"unresolved",None,"observation_unavailable_at_cutoff")]
        elif kind=="foreign_observation":
            rows.append(record(raw,"alpha","codigo","verde",6,"foreign",scope="foreign"))
            cutoffs=[(10,"unresolved",None,"observation_unavailable_at_cutoff")]
        elif kind=="foreign_untyped":
            append(raw,"O codigo de alpha é verde.",6,"foreign",scope="foreign")
        elif kind=="question_witness":
            rows.append(record(raw,"alpha","codigo","azul",6,"b",text="O codigo de alpha é azul?"))
            cutoffs=[(10,"unresolved",None,"typed_witness_mismatch")]
        elif kind=="late_admission":
            rows.append(record(raw,"alpha","codigo","azul",15,"b"))
            cutoffs=[(10,"unresolved",None,"observation_unavailable_at_cutoff"),(20,"unresolved",None,"observation_after_admission")]
        elif kind=="future_untyped":
            append(raw,"O codigo de beta é verde.",15,"b")
            cutoffs=[(10,"hypothesis","azul",None),(20,"unresolved",None,"unclassified_entity_occurrence")]
        elif kind=="coverage_cap":
            for i in range(4):append(raw,f"Registro alpha item{i}.",6+i,"extra"+str(i))
            cutoffs=[(10,"unresolved",None,"entity_coverage_cap")]
        elif kind!="direct":raise ValueError(kind)
        for i in range(max(0,n-raw.count)):
            append(raw,f"Registro item{i} contém lote{i}.",1,"noise"+str(i))
        props.publish(SCOPE,10,rows)
        if kind=="future_untyped":
            # At 30 supervisor explicitly admits the formerly unclassified
            # witness. This is a new snapshot, not automatic truth admission.
            oid=next(e["observation_id"] for e in raw.ordered_from(0) if e["event"]["source_id"]=="b")
            props.publish(SCOPE,30,rows+[{"hierarchy":SCOPE,"entity":"beta","property":"codigo","value":"verde","lineage":"b","evidence_id":oid}])
            cutoffs.extend([(30,"conflict",None,None),(10,"hypothesis","azul",None)])
    identity=TemporalIdentityRegistry(root/"identity");props=PropertyRegistry(root/"props")
    before=(identity.journal.index_path.read_bytes(),props.journal.index_path.read_bytes())
    results=[]
    with CompactObservationStore(root/"raw",compress=True) as raw:
        seq=raw.last_sequence;rows_before=raw.ordered_from(0)
        bound=BoundPropertyInference(identity,props,raw);core=PropertyInference(identity,props)
        if compare_cached:
            from .temporal_raw_view import TemporalRawView,CachedBoundPropertyInference
            t=monotonic();view=TemporalRawView(raw);cold_ms=(monotonic()-t)*1000
            cached=CachedBoundPropertyInference(identity,props,raw,view)
        for cutoff,status,value,reason in cutoffs:
            prev=core.query(SCOPE,"alpha","codigo",cutoff)
            t=monotonic();out=bound.query(SCOPE,"alpha","codigo",cutoff,max_rows=2 if kind=="coverage_cap" else 64);elapsed=(monotonic()-t)*1000
            passed=out["status"]==status and out["value"]==value and (reason is None or out["reason"]==reason)
            entry={"kind":kind,"n":raw.count,"cutoff":cutoff,"previous":prev,"bound":out,"passed":passed,"elapsed_ms":elapsed}
            if compare_cached:
                def without_times(result):
                    return {k:({x:y for x,y in v.items() if x not in ("preparation_ms","audit_ms")} if k in ("audit","raw_binding") else v) for k,v in result.items()}
                timings=[]
                for _ in range(10 if n==10000 else 1):
                    t=monotonic();warm=cached.query(SCOPE,"alpha","codigo",cutoff,max_rows=2 if kind=="coverage_cap" else 64)
                    timings.append((monotonic()-t)*1000)
                    assert without_times(warm)==without_times(out)
                entry.update(cached=warm,cold_view_ms=cold_ms,warm_ms=timings,exact_parity=True)
            results.append(entry)
        if kind=="other_property":
            capped=bound.query(SCOPE,"alpha","codigo",10,max_reads=1)
            assert capped["reason"]=="audit_read_cap"
            if compare_cached:assert cached.query(SCOPE,"alpha","codigo",10,max_reads=1)["reason"]=="audit_read_cap"
        assert rows_before==raw.ordered_from(0) and seq==raw.last_sequence
    assert before==(identity.journal.index_path.read_bytes(),props.journal.index_path.read_bytes())
    return results

def main():
    assert native_bdr_available()
    kinds=("direct","other_property","alias_agreement","alias_conflict","untyped_conflict","untyped_other_property",
           "wrong_value","wrong_lineage","wrong_property","wrong_entity","missing_observation","foreign_observation",
           "foreign_untyped","question_witness","late_admission","future_untyped","coverage_cap")
    report={"protocol":"mcn-bound-property-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for kind in kinds:
            report["cases"].extend(scenario(Path(tmp)/kind,kind,10000 if kind=="future_untyped" else 100))
    report["logical_memory_unchanged"]=True
    p=Path("benchmark-results/mcn-property-witnesses.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_PROPERTY_WITNESS_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert all(c["passed"] for c in report["cases"])
    assert report["cases"][-5]["kind"]=="future_untyped"
    history=[c for c in report["cases"] if c["kind"]=="future_untyped" and c["cutoff"]==10]
    assert history[0]["bound"]["raw_binding"]["witnesses"]==history[1]["bound"]["raw_binding"]["witnesses"]
if __name__=="__main__":main()
