"""Paired JSON/binary, double/single suffix replay, repeated timings."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from statistics import median
from memoria_resolutiva.bdr_store import native_bdr_available
from .committed_observations import CommittedObservationStore
from .bench_anchored_temporal_view import populate,disk
from .bench_property_witnesses import append
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import TemporalRawView,CachedBoundPropertyInference
from .anchored_temporal_view import AnchoredTemporalView
from .binary_temporal_view import SingleReadAnchoredView,BinaryAnchoredView
from .bench_incremental_raw_view import normalize
from .scale_m2 import SCOPE

def measure(root,n):
    key=os.urandom(32);i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    i.publish(SCOPE,0,[])
    j=AnchoredTemporalView(root/"json",key);b=BinaryAnchoredView(root/"binary",key)
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        a=populate(raw,n);p.publish(SCOPE,10,[a]);v=IncrementalRawView(raw)
        t=monotonic();ja,js=j.seal(raw,v);jt=(monotonic()-t)*1000
        t=monotonic();ba,bs=b.seal(raw,v);bt=(monotonic()-t)*1000
    del v
    arms={"json_double":(j,ja),"json_single":(SingleReadAnchoredView(root/"json",key),ja),"binary_single":(b,ba)}
    result={"n":n,"json_bytes":js,"binary_bytes":bs,"json_disk":disk(root/"json"),"binary_disk":disk(root/"binary"),
            "json_seal_ms":jt,"binary_seal_ms":bt,"restores":[]}
    for batch in (0,1,10,100):
        with CommittedObservationStore(root/"raw",compress=True) as raw:
            for k in range(batch):
                if batch==1:append(raw,"O codigo de alpha é verde.",20,"future")
                elif batch==10 and k==0:append(raw,"O peso de alpha é leve.",7,"backdated")
                else:append(raw,f"Registro extra{batch}_{k}.",3,f"extra{batch}_{k}",scope="foreign" if k%4==0 else SCOPE)
            before=raw.last_sequence
            t=monotonic();fresh=TemporalRawView(raw);rebuild=(monotonic()-t)*1000
            control=CachedBoundPropertyInference(i,p,raw,fresh)
            expected=[normalize(control.query(SCOPE,"alpha","codigo",s)) for s in (10,20,100)]
            outcomes={k:{"times":[],"decode":[],"suffix":[]} for k in arms}
            labels=list(arms)
            # Rotate order to reduce systematic cache/order bias.
            for repeat in range(5):
                for label in labels[repeat%3:]+labels[:repeat%3]:
                    cp,anchor=arms[label]
                    t=monotonic();view,stats=cp.reopen(raw,anchor);elapsed=(monotonic()-t)*1000
                    assert view._scopes==fresh._scopes
                    assert stats["raw_reads"]==(2 if label=="json_double" else 1)*(raw.count-n)
                    q=CachedBoundPropertyInference(i,p,raw,view)
                    assert [normalize(q.query(SCOPE,"alpha","codigo",s)) for s in (10,20,100)]==expected
                    o=outcomes[label];o["times"].append(elapsed);o["decode"].append(stats["decode_ms"]);o["suffix"].append(stats["suffix_ms"])
                    o["reads"]=stats["raw_reads"]
                    del q,view
            for o in outcomes.values():
                o["median_ms"]=median(o["times"]);o["median_decode_ms"]=median(o["decode"]);o["median_suffix_ms"]=median(o["suffix"])
            strict=None
            if batch==0:
                t=monotonic();strict_view,stats=b.checkpoints.reopen(raw,ba["body"]["receipt"]);strict=(monotonic()-t)*1000
                assert strict_view._scopes==fresh._scopes and stats["raw_reads"]==n
            assert raw.last_sequence==before and raw.audit_chain()==raw.count
            result["restores"].append({"suffix":raw.count-n,"rebuild_ms":rebuild,"binary_strict_ms":strict,"arms":outcomes,"parity":True})
    return result

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-binary-anchored-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for n in (100,1000,10000):report["cases"].append(measure(Path(tmp)/str(n),n))
    p=Path("benchmark-results/mcn-binary-temporal-view.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_BINARY_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
