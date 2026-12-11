"""Measure trusted checkpoint restoration and atomic chain costs."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .committed_observations import CommittedObservationStore
from .compact_observations import CompactObservationStore
from .bench_property_witnesses import append,record
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import TemporalRawView,CachedBoundPropertyInference
from .anchored_temporal_view import AnchoredTemporalView
from .bench_incremental_raw_view import normalize
from .scale_m2 import SCOPE

def disk(root):return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
def populate(raw,n):
    a=record(raw,"alpha","codigo","azul",5,"a")
    for j in range(n-1):append(raw,f"Registro item{j} contém lote{j}.",1,"noise"+str(j))
    return a

def measure(root,n):
    key=os.urandom(32)
    with CompactObservationStore(root/"plain",compress=True) as raw:
        t=monotonic();base_a=populate(raw,n);plain_ms=(monotonic()-t)*1000
    plain_disk=disk(root/"plain")
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    i.publish(SCOPE,0,[])
    cp=AnchoredTemporalView(root/"index",key)
    with CommittedObservationStore(root/"chain",compress=True) as raw:
        t=monotonic();a=populate(raw,n);chain_ms=(monotonic()-t)*1000
        assert a==base_a
        p.publish(SCOPE,10,[a])
        v=IncrementalRawView(raw)
        t=monotonic();anchor,size=cp.seal(raw,v);seal_ms=(monotonic()-t)*1000
    chain_disk=disk(root/"chain")
    result={"n":n,"plain_ingest_ms":plain_ms,"chain_ingest_ms":chain_ms,"plain_file_bytes":plain_disk,
            "chain_file_bytes":chain_disk,"seal_ms":seal_ms,"checkpoint_serialized_bytes":size,"restores":[]}
    cp=AnchoredTemporalView(root/"index",key)
    for batch in (0,1,10,100):
        with CommittedObservationStore(root/"chain",compress=True) as raw:
            for j in range(batch):
                if batch==1:append(raw,"O codigo de alpha é verde.",20,"future")
                elif batch==10 and j==0:append(raw,"O peso de alpha é leve.",7,"backdated")
                else:append(raw,f"Registro extra{batch}_{j}.",3,f"extra{batch}_{j}",scope="foreign" if j%4==0 else SCOPE)
            t=monotonic();restored,stats=cp.reopen(raw,anchor);fast_ms=(monotonic()-t)*1000
            t=monotonic();fresh=TemporalRawView(raw);rebuild_ms=(monotonic()-t)*1000
            assert restored._scopes==fresh._scopes
            assert stats["raw_reads"]==2*(raw.count-n)
            q=CachedBoundPropertyInference(i,p,raw,restored);control=CachedBoundPropertyInference(i,p,raw,fresh)
            checks=[]
            for cutoff in (10,20,100):
                actual=q.query(SCOPE,"alpha","codigo",cutoff)
                assert normalize(actual)==normalize(control.query(SCOPE,"alpha","codigo",cutoff))
                checks.append({"cutoff":cutoff,"status":actual["status"],"reason":actual["reason"]})
            strict_ms=None
            if batch==0:
                t=monotonic();strict,_=cp.checkpoints.reopen(raw,anchor["body"]["receipt"]);strict_ms=(monotonic()-t)*1000
                assert strict._scopes==restored._scopes
            t=monotonic();assert raw.audit_chain()==raw.count
            audit_ms=(monotonic()-t)*1000
            result["restores"].append({"batch":batch,"suffix":raw.count-n,"n":raw.count,"fast_ms":fast_ms,
                "rebuild_ms":rebuild_ms,"strict_ms":strict_ms,"full_chain_audit_ms":audit_ms,"stats":stats,"checks":checks,"parity":True})
    return result

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-anchored-temporal-view-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for n in (100,1000,10000):report["cases"].append(measure(Path(tmp)/str(n),n))
    p=Path("benchmark-results/mcn-anchored-temporal-view.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_ANCHORED_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
