import json
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.compact_observations import CompactObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView
from research.cognitive_navigator.persisted_temporal_view import PersistedTemporalView,encode_view
from research.cognitive_navigator.temporal_raw_view import StaleRawView
from research.cognitive_navigator.m1 import canonical_json
from research.cognitive_navigator.scale_m2 import SCOPE

pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")

def test_forged_missing_posting_rejected(tmp_path):
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro alpha.",1,"a")
        cp=PersistedTemporalView(tmp_path/"index")
        obj=json.loads(encode_view(IncrementalRawView(raw)))
        obj["scopes"][0][2].pop()
        receipt=cp.persistence.store_bytes(canonical_json(obj).encode())
        with pytest.raises(ValueError,match="incomplete postings"):cp.reopen(raw,receipt)

def test_equal_stamp_different_raw_rejected(tmp_path):
    cp=PersistedTemporalView(tmp_path/"index")
    with CompactObservationStore(tmp_path/"a",compress=True) as a:
        append(a,"Registro alpha.",1,"a");r,_=cp.save(IncrementalRawView(a))
    with CompactObservationStore(tmp_path/"b",compress=True) as b:
        append(b,"Registro beta.",1,"a")
        with pytest.raises(ValueError,match="raw occurrence mismatch"):cp.reopen(b,r)

def test_empty_checkpoint_and_stale(tmp_path):
    cp=PersistedTemporalView(tmp_path/"index")
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        v=IncrementalRawView(raw);r,_=cp.save(v)
        loaded,stats=cp.reopen(raw,r)
        assert stats["raw_reads"]==0 and loaded._scopes=={}
        append(raw,"Registro alpha.",1,"a")
        with pytest.raises(StaleRawView):cp.reopen(raw,r)
        assert loaded.refresh()["added"]==1
        new,_=cp.save(loaded)
        assert cp.reopen(raw,new)[0]._scopes==loaded._scopes
