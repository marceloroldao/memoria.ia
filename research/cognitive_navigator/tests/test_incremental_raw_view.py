import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.compact_observations import CompactObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
from research.cognitive_navigator.scale_m2 import SCOPE
from research.cognitive_navigator.temporal_raw_view import TemporalRawView,StaleRawView
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView

pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")

def test_empty_new_scope_duplicate_and_retroactive(tmp_path):
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        v=IncrementalRawView(raw)
        oid=append(raw,"O codigo de alpha é azul.",10,"a")
        append(raw,"O codigo de alpha é verde.",5,"b")
        append(raw,"O codigo de alpha é preto.",1,"foreign",scope="foreign")
        assert v.refresh()["raw_reads"]==3
        assert v._scopes==TemporalRawView(raw)._scopes
        nav,ids,count=v.session(SCOPE,5,1)
        assert count==1 and oid not in ids
        assert nav.refine_text("alpha")["status"]=="candidates"
        assert v.session(SCOPE,10,1)[0].refine_text("alpha")["status"]=="bounded"
        e=raw.get(oid);assert raw.append(e["event"],provenance=e["provenance"])[1]
        assert v.refresh()["raw_reads"]==0

def test_incomplete_suffix_fails_closed_and_retry(tmp_path,monkeypatch):
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro a.",1,"a");v=IncrementalRawView(raw)
        previous=v._scopes
        append(raw,"Registro b.",2,"b")
        original=raw.ordered_from
        monkeypatch.setattr(raw,"ordered_from",lambda offset=0:())
        with pytest.raises(StaleRawView):v.refresh()
        assert v._scopes is previous
        with pytest.raises(StaleRawView):v.session(SCOPE,2,64)
        monkeypatch.setattr(raw,"ordered_from",original)
        assert v.refresh()["added"]==1 and v._scopes==TemporalRawView(raw)._scopes

def test_untouched_scope_reused(tmp_path):
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro a.",1,"a");append(raw,"Registro x.",1,"x",scope="foreign")
        v=IncrementalRawView(raw);foreign=v._scopes["foreign"]
        append(raw,"Registro b.",2,"b");v.refresh()
        assert v._scopes["foreign"] is foreign
