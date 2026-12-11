"""Native BDR checkpoint/reopen, exact parity and isolated Python allocation."""
import json
import gc
import tracemalloc
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .compact_observations import CompactObservationStore
from .bench_property_witnesses import append,record
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .temporal_raw_view import TemporalRawView,CachedBoundPropertyInference,StaleRawView
from .incremental_raw_view import IncrementalRawView
from .persisted_temporal_view import PersistedTemporalView
from .bench_incremental_raw_view import normalize
from .scale_m2 import SCOPE

def disk(root):return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
def measured_memory(fn):
    gc.collect();tracemalloc.start()
    try:
        obj=fn();current,peak=tracemalloc.get_traced_memory()
        return obj,{"retained_python_bytes":current,"peak_python_bytes":peak}
    finally:tracemalloc.stop()

def measure(root,n):
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    i.publish(SCOPE,0,[])
    checkpoint=PersistedTemporalView(root/"index")
    with CompactObservationStore(root/"raw",compress=True) as raw:
        a=record(raw,"alpha","codigo","azul",5,"a")
        p.publish(SCOPE,10,[a])
        append(raw,"O codigo de alpha é verde.",20,"future")
        append(raw,"O codigo de alpha é preto.",1,"foreign",scope="foreign")
        for j in range(n-3):append(raw,f"Registro item{j} contém lote{j}.",1,"noise"+str(j))
        t=monotonic();v=IncrementalRawView(raw);build_ms=(monotonic()-t)*1000
        t=monotonic();receipt,size=checkpoint.save(v);save_ms=(monotonic()-t)*1000
        assert checkpoint.save(v)[0]==receipt
        disk_initial=disk(root/"index")
    del v
    # Actual close and reopen of raw native database and snapshot persistence.
    checkpoint=PersistedTemporalView(root/"index")
    with CompactObservationStore(root/"raw",compress=True) as raw:
        t=monotonic();restored,stats=checkpoint.reopen(raw,receipt);reopen_ms=(monotonic()-t)*1000
        t=monotonic();fresh=TemporalRawView(raw);rebuild_ms=(monotonic()-t)*1000
        assert restored._scopes==fresh._scopes
        q=CachedBoundPropertyInference(i,p,raw,restored);control=CachedBoundPropertyInference(i,p,raw,fresh)
        queries=[]
        for cutoff in (4,10,20,100):
            t=monotonic();out=q.query(SCOPE,"alpha","codigo",cutoff);ms=(monotonic()-t)*1000
            assert normalize(out)==normalize(control.query(SCOPE,"alpha","codigo",cutoff))
            queries.append({"cutoff":cutoff,"status":out["status"],"reason":out["reason"],"warm_ms":ms})
        seq=raw.last_sequence
        memview,mem=measured_memory(lambda:checkpoint.reopen(raw,receipt)[0])
        assert memview._scopes==fresh._scopes
        del memview
        assert raw.last_sequence==seq
        append(raw,"O peso de alpha é leve.",7,"backdated")
        try:checkpoint.reopen(raw,receipt)
        except StaleRawView:pass
        else:raise AssertionError("stale checkpoint accepted")
        delta=restored.refresh();assert delta["added"]==1
        second,_=checkpoint.save(restored)
        assert second!=receipt
        assert checkpoint.reopen(raw,second)[0]._scopes==TemporalRawView(raw)._scopes
        final_disk=disk(root/"index")
    return {"n":n,"build_ms":build_ms,"save_ms":save_ms,"rebuild_ms":rebuild_ms,"reopen_ms":reopen_ms,
            "stats":stats,"initial_index_file_bytes":disk_initial,"two_snapshot_file_bytes":final_disk,
            "python_memory":mem,"receipt":receipt.as_dict(),"queries":queries,"exact_parity":True}

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-persisted-temporal-view-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for n in (100,1000,10000):report["cases"].append(measure(Path(tmp)/str(n),n))
    p=Path("benchmark-results/mcn-persisted-temporal-view.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_PERSISTED_VIEW_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
