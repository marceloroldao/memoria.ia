"""Compare retained derived checkpoint bytes against unbounded history."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .committed_observations import CommittedObservationStore
from .bench_anchored_temporal_view import populate,disk
from .bench_property_witnesses import append
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import TemporalRawView
from .binary_temporal_view import BinaryAnchoredView
from .rotating_checkpoints import Rotation
from .scale_m2 import SCOPE

def measure(root,n):
    key=os.urandom(32);rotation=Rotation(root/"rotation",key);unbounded=BinaryAnchoredView(root/"unbounded",key)
    result={"initial_n":n,"rounds":[]}
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        populate(raw,n);v=IncrementalRawView(raw);floor=None
        for g in range(1,7):
            if g>1:
                for j in range(10):append(raw,f"Registro extra{g}_{j}.",g,f"new{g}_{j}",scope=SCOPE)
                v.refresh()
            t=monotonic();pub=rotation.publish(raw,v,floor=floor);publish_ms=(monotonic()-t)*1000
            floor=pub["floor"];assert pub["changed"]
            unbounded.seal(raw,v)
            fresh=TemporalRawView(raw)
            t=monotonic();loaded,stats=rotation.recover(raw,floor=floor);recovery_ms=(monotonic()-t)*1000
            assert loaded._scopes==fresh._scopes
            previous_reads=None
            if g>1:
                prev,ps=rotation.recover(raw,floor=floor,previous=True)
                assert prev._scopes==fresh._scopes and ps["explicit_fallback"]
                previous_reads=ps["raw_reads"]
            before=(raw.count,raw.commitment,raw.last_sequence)
            assert not rotation.publish(raw,v,floor=floor)["changed"]
            assert before==(raw.count,raw.commitment,raw.last_sequence)
            dirs=[p for p in rotation.root.iterdir() if p.is_dir()]
            assert len(dirs)==min(g,2)
            result["rounds"].append({"generation":g,"n":raw.count,"retained":len(dirs),"rotation_bytes":disk(rotation.root),
                "unbounded_bytes":disk(root/"unbounded"),"publish_ms":publish_ms,"recover_ms":recovery_ms,
                "current_raw_reads":stats["raw_reads"],"previous_raw_reads":previous_reads,"parity":True})
        assert raw.audit_chain()==raw.count
    return result

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-checkpoint-rotation-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for n in (100,1000,10000):report["cases"].append(measure(Path(tmp)/str(n),n))
    p=Path("benchmark-results/mcn-checkpoint-rotation.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_ROTATION_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
