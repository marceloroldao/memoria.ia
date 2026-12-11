import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.identity_r7 import ConservativeIdentityView,TemporalIdentityRegistry,digest_words,words_digest
from research.cognitive_navigator.bench_identity_r6 import pair
from research.cognitive_navigator.scale_m2 import SCOPE

def test_same_lineage_hint_not_identity():
    v=ConservativeIdentityView(pair("alpha","beta",same_lineage=True),SCOPE).resolve("alpha")
    assert v["aliases"]==[] and v["uncertain"]==["beta"]
    assert len(v["insufficient_hints"][0]["evidence_ids"])==4

def test_no_transitive_hint_and_scope():
    rows=pair("alpha","beta")+pair("beta","gamma",context="second",prefix="second")+pair("alpha","foreign",hierarchy="foreign",prefix="foreign")
    v=ConservativeIdentityView(rows,SCOPE).resolve("alpha")
    assert v["aliases"]==["beta"] and v["uncertain"]==[]

def test_digest_words():
    d="0123456789abcdef"*4
    assert words_digest(digest_words(d))==d
    with pytest.raises(ValueError):words_digest([1,2,3])

def test_actual_r7_history_and_scope(tmp_path):
    if not native_bdr_available():pytest.skip("native BDR unavailable")
    r=TemporalIdentityRegistry(tmp_path)
    first=r.publish(SCOPE,10,pair("alpha","beta"))
    assert r.publish(SCOPE,10,pair("alpha","beta"))==first
    with pytest.raises(ValueError):r.publish(SCOPE,9,[])
    with pytest.raises(ValueError):r.publish(SCOPE,10,[])
    with pytest.raises(ValueError):r.publish(SCOPE,11,pair("alpha","beta",hierarchy="foreign"))
    second=r.publish(SCOPE,20,[])
    foreign=r.publish("foreign",99,pair("alpha","beta",hierarchy="foreign"))
    r=TemporalIdentityRegistry(tmp_path)
    assert r.select(SCOPE,sequence=15)[0]==first
    assert r.select(SCOPE,revision_id=first.revision_id)[1].resolve("alpha")["aliases"]==["beta"]
    assert r.select(SCOPE)[0]==second and r.select(SCOPE)[1].resolve("alpha")["aliases"]==[]
    assert r.select(SCOPE,revision_id=foreign.revision_id)==(None,None)
    assert r.select(SCOPE,sequence=0)==(None,None)
