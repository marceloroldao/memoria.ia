import copy
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.committed_observations import CommittedObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView
from research.cognitive_navigator.temporal_raw_view import TemporalRawView,StaleRawView
from research.cognitive_navigator.binary_temporal_view import BinaryAnchoredView,SingleReadAnchoredView,encode_binary,decode_binary
from research.cognitive_navigator.anchored_temporal_view import AnchoredTemporalView
pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")
KEY=b"k"*32

def test_binary_roundtrip_strict_and_invalid_frames(tmp_path):
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro alpha.",2,"a")
        append(raw,"Registro alpha.",1,"b",scope="foreign")
        v=IncrementalRawView(raw);b=encode_binary(v)
        assert decode_binary(b,v._stamp)[0]==v._scopes
        for invalid in (b[:-1],b+b"x",b"BAD"+b[3:]):
            with pytest.raises(ValueError):decode_binary(invalid,v._stamp)
        cp=BinaryAnchoredView(tmp_path/"index",KEY)
        anchor,_=cp.seal(raw,v)
        assert cp.checkpoints.reopen(raw,anchor["body"]["receipt"])[0]._scopes==v._scopes
        assert cp.reopen(raw,anchor)[1]["raw_reads"]==0
        forged=copy.deepcopy(anchor);forged["body"]["head"]="00"*32
        with pytest.raises(ValueError,match="untrusted"):cp.reopen(raw,forged)

def test_single_suffix_reads_and_failed_commitment(tmp_path,monkeypatch):
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro alpha.",2,"a");v=IncrementalRawView(raw)
        j=AnchoredTemporalView(tmp_path/"json",KEY);ja,_=j.seal(raw,v)
        b=BinaryAnchoredView(tmp_path/"bin",KEY);ba,_=b.seal(raw,v)
        append(raw,"Registro alpha novo.",1,"backdated")
        original=raw.ordered_from;calls=[]
        def counted(offset=0):
            calls.append(offset);return original(offset)
        monkeypatch.setattr(raw,"ordered_from",counted)
        single=SingleReadAnchoredView(tmp_path/"json",KEY)
        x,s=single.reopen(raw,ja)
        assert calls==[1] and s["raw_reads"]==1
        calls.clear();y,s=b.reopen(raw,ba)
        assert calls==[1] and s["raw_reads"]==1 and x._scopes==y._scopes
        calls.clear();z,s=j.reopen(raw,ja)
        assert calls==[1,1] and s["raw_reads"]==2 and z._scopes==x._scopes
        assert y._scopes==TemporalRawView(raw)._scopes
        raw._head=b"\x00"*32
        with pytest.raises(StaleRawView,match="commitment"):b.reopen(raw,ba)
