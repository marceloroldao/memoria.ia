import copy
import os
import subprocess
import sys
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.committed_observations import CommittedObservationStore,HEAD
from research.cognitive_navigator.compact_observations import CompactObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView
from research.cognitive_navigator.temporal_raw_view import StaleRawView,TemporalRawView
from research.cognitive_navigator.anchored_temporal_view import AnchoredTemporalView

pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")
KEY=b"k"*32

def test_anchor_and_duplicate_and_format(tmp_path):
    cp=AnchoredTemporalView(tmp_path/"cp",KEY)
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        oid=append(raw,"Registro alpha.",1,"a")
        h=raw.commitment;e=raw.get(oid)
        assert raw.append(e["event"],provenance=e["provenance"])[1] and raw.commitment==h
        anchor,_=cp.seal(raw,IncrementalRawView(raw))
        assert cp.reopen(raw,anchor)[1]["raw_reads"]==0
        forged=copy.deepcopy(anchor);forged["body"]["head"]="00"*32
        with pytest.raises(ValueError,match="untrusted"):cp.reopen(raw,forged)
        with pytest.raises(ValueError,match="untrusted"):AnchoredTemporalView(tmp_path/"cp",b"x"*32).reopen(raw,anchor)
        append(raw,"Registro beta.",0,"b")
        v,s=cp.reopen(raw,anchor)
        assert s["replayed"]==1 and v._scopes==TemporalRawView(raw)._scopes
    with pytest.raises(ValueError):CompactObservationStore(tmp_path/"raw",compress=True)

def test_same_stamp_other_corpus_and_prefix_tamper(tmp_path):
    cp=AnchoredTemporalView(tmp_path/"cp",KEY)
    with CommittedObservationStore(tmp_path/"a",compress=True) as a:
        append(a,"Registro alpha.",1,"a")
        append(a,"Registro boundary.",2,"b")
        anchor,_=cp.seal(a,IncrementalRawView(a))
    with CommittedObservationStore(tmp_path/"b",compress=True) as b:
        append(b,"Registro different.",1,"a")
        append(b,"Registro boundary.",2,"b")
        with pytest.raises(StaleRawView,match="commitment"):cp.reopen(b,anchor)
    # Demonstrate out-of-band valid-frame replacement: no ordinary writer
    # permits it. Full audit detects provenance change even if event ID stays.
    from research.cognitive_navigator.compact_observations import id_key,encode
    from memoria_resolutiva.structural_observation import _canonical_json
    with CommittedObservationStore(tmp_path/"a",compress=True) as a:
        oid=a.observation_id_at(0);e=a.get(oid);e["provenance"]["hierarchy_id"]="foreign"
        a._db.put_many([(id_key(oid),encode(_canonical_json(e),True))],True)
        with pytest.raises(ValueError,match="chain mismatch"):a.audit_chain()
        with pytest.raises(StaleRawView):cp.reopen(a,anchor)

def test_process_exit_after_durable_ack(tmp_path):
    code="""from research.cognitive_navigator.committed_observations import CommittedObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
import os,sys
r=CommittedObservationStore(sys.argv[1],compress=True)
for j in range(12):append(r,f'Registro item{j}.',j,str(j))
assert r.durable_sequence==r.last_sequence
os._exit(0)
"""
    subprocess.run([sys.executable,"-c",code,str(tmp_path/"raw")],check=True)
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        assert raw.count==12 and raw.audit_chain()==12
