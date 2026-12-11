"""Native matched suffix refresh vs full metadata rebuild."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .compact_observations import CompactObservationStore
from .bench_property_witnesses import append,record
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .temporal_raw_view import TemporalRawView,CachedBoundPropertyInference
from .incremental_raw_view import IncrementalRawView
from .scale_m2 import SCOPE

def normalize(result):
    return {k:({x:y for x,y in v.items() if x not in ("preparation_ms","audit_ms")} if k in ("audit","raw_binding") else v) for k,v in result.items()}

def measure(root,n):
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    i.publish(SCOPE,0,[])
    report={"initial_n":n,"batches":[]}
    with CompactObservationStore(root/"raw",compress=True) as raw:
        a=record(raw,"alpha","codigo","azul",5,"a")
        p.publish(SCOPE,10,[a])
        for j in range(n-1):append(raw,f"Registro item{j} contém lote{j}.",1,"noise"+str(j))
        t=monotonic();v=IncrementalRawView(raw);report["initial_build_ms"]=(monotonic()-t)*1000
        q=CachedBoundPropertyInference(i,p,raw,v)
        assert q.query(SCOPE,"alpha","codigo",10)["status"]=="hypothesis"
        before=(i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        for batch in (1,10,100):
            # New future contradiction, then backdated observation, then mixed
            # irrelevant/foreign occurrences. Raw order is not admission order.
            for j in range(batch):
                if batch==1:append(raw,"O codigo de alpha é verde.",20,"future")
                elif batch==10 and j==0:append(raw,"O peso de alpha é leve.",7,"backdated")
                elif j%4==0:append(raw,f"Registro alpha externo{batch}_{j}.",2,f"foreign{batch}_{j}",scope="foreign")
                else:append(raw,f"Registro extra{batch}_{j} contém lote{j}.",3,f"extra{batch}_{j}")
            assert q.query(SCOPE,"alpha","codigo",10)["reason"]=="stale_raw_view"
            t=monotonic();delta=v.refresh();inc=(monotonic()-t)*1000
            t=monotonic();full=TemporalRawView(raw);rebuild=(monotonic()-t)*1000
            assert v._scopes==full._scopes
            assert delta["added"]==delta["raw_reads"]==batch
            control=CachedBoundPropertyInference(i,p,raw,full)
            checks=[]
            for cutoff in (4,10,20,100):
                t=monotonic();actual=q.query(SCOPE,"alpha","codigo",cutoff);warm=(monotonic()-t)*1000
                expected=control.query(SCOPE,"alpha","codigo",cutoff)
                assert normalize(actual)==normalize(expected)
                checks.append({"cutoff":cutoff,"status":actual["status"],"reason":actual["reason"],"warm_ms":warm})
            if batch==1:
                assert checks[1]["status"]=="hypothesis" and checks[2]["status"]=="unresolved"
            else:assert checks[1]["reason"]=="unclassified_entity_occurrence"
            # Duplicate exact raw event is idempotent; no new index transaction.
            e=raw.get(a["evidence_id"]);old=raw.last_sequence
            assert raw.append(e["event"],provenance=e["provenance"])[1]
            assert raw.last_sequence==old and v.refresh()["added"]==0
            report["batches"].append({"batch":batch,"n":raw.count,"incremental_ms":inc,"rebuild_ms":rebuild,
                "speedup":rebuild/inc,"delta":delta,"checks":checks,"exact_index_parity":True})
        assert before==(i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        assert v.refresh()["raw_reads"]==0
    return report

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-incremental-raw-view-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for n in (100,1000,10000):report["cases"].append(measure(Path(tmp)/str(n),n))
    p=Path("benchmark-results/mcn-incremental-raw-view.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_INCREMENTAL_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
