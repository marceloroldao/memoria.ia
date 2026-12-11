import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.compact_observations import CompactObservationStore
from research.cognitive_navigator.bench_property_witnesses import append,record
from research.cognitive_navigator.scale_m2 import SCOPE
from research.cognitive_navigator.temporal_raw_view import TemporalRawView,StaleRawView,CachedBoundPropertyInference
from research.cognitive_navigator.identity_r7 import TemporalIdentityRegistry
from research.cognitive_navigator.property_r8 import PropertyRegistry

def test_temporal_postings_cutoff_before_cap_and_scope(tmp_path):
    if not native_bdr_available():pytest.skip("native BDR unavailable")
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        early=append(raw,"O codigo de alpha é azul.",5,"a")
        for i in range(8):append(raw,f"Registro alpha item{i}.",20+i,"b"+str(i))
        foreign=append(raw,"O codigo de alpha é verde.",1,"foreign",scope="foreign")
        view=TemporalRawView(raw)
        nav,tids,n=view.session(SCOPE,10,2)
        assert n==1 and early in tids and foreign not in tids
        result=nav.refine_text("alpha")
        assert result["status"]=="candidates" and len(result["matches"])==1
        assert nav.witnesses(tids[early])["source_text"]=="O codigo de alpha é azul."
        assert view.session(SCOPE,40,2)[0].refine_text("alpha")["status"]=="bounded"
        assert view.session("foreign",10,2)[2]==1
        append(raw,"Registro extra.",1,"later")
        with pytest.raises(StaleRawView):view.session(SCOPE,10,2)

def test_stale_query_and_rebuild(tmp_path):
    if not native_bdr_available():pytest.skip("native BDR unavailable")
    i=TemporalIdentityRegistry(tmp_path/"i");p=PropertyRegistry(tmp_path/"p")
    i.publish(SCOPE,0,[])
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        a=record(raw,"alpha","codigo","azul",5,"a")
        p.publish(SCOPE,10,[a])
        v=TemporalRawView(raw);q=CachedBoundPropertyInference(i,p,raw,v)
        assert q.query(SCOPE,"alpha","codigo",10)["status"]=="hypothesis"
        append(raw,"O codigo de alpha é verde.",6,"late")
        assert q.query(SCOPE,"alpha","codigo",10)["reason"]=="stale_raw_view"
        q=CachedBoundPropertyInference(i,p,raw,TemporalRawView(raw))
        assert q.query(SCOPE,"alpha","codigo",10)["reason"]=="unclassified_entity_occurrence"
