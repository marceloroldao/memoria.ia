import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.committed_observations import CommittedObservationStore
from research.cognitive_navigator.bench_property_witnesses import append,record
from research.cognitive_navigator.bench_identity_r6 import pair
from research.cognitive_navigator.identity_r7 import TemporalIdentityRegistry
from research.cognitive_navigator.property_r8 import PropertyRegistry
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView
from research.cognitive_navigator.temporal_raw_view import CachedBoundPropertyInference
from research.cognitive_navigator.separated_lexical_goals import SeparatedGoalTools
from research.cognitive_navigator.identity_retention import RetainedIdentityRegistry
from research.cognitive_navigator.scale_m2 import SCOPE

pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")
A={"entity":"alpha","sequence":30}
P={**A,"property":"vazao"}

@pytest.fixture
def setup(tmp_path):
    i=TemporalIdentityRegistry(tmp_path/"identity");p=PropertyRegistry(tmp_path/"properties")
    i.publish(SCOPE,0,pair("alpha","beta"));i.publish(SCOPE,20,[])
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        rows=[record(raw,"alpha","vazao","alta",5,"a")]
        p.publish(SCOPE,10,rows)
        v=IncrementalRawView(raw);resolver=CachedBoundPropertyInference(i,p,raw,v)
        yield raw,i,p,v,resolver,rows

def tools(setup):
    raw,i,p,v,resolver,rows=setup
    return SeparatedGoalTools(SCOPE,40,i,p,resolver)

def test_raw_append_even_after_refresh_invalidates_receipt(setup):
    raw,i,p,v,r,rows=setup;t=tools(setup)
    assert t.direct_label(A,"vazão")=="vazao"
    append(raw,"Registro outro.",1,"new");v.refresh()
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.call("property_at",P)
    assert not t.packets

def test_property_revision_change_blocks(setup):
    raw,i,p,v,r,rows=setup;t=tools(setup)
    t.direct_label(A,"vazão");p.publish(SCOPE,25,rows)
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.call("property_at",P)
    assert not t.packets

def test_identity_readmission_blocks(setup):
    raw,i,p,v,r,rows=setup;t=tools(setup)
    t.direct_label(A,"vazão");i.publish(SCOPE,25,pair("alpha","beta"))
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.call("property_at",P)
    assert not t.packets

@pytest.mark.parametrize("status,value",[("hypothesis","alta"),("conflict",None),("unresolved","alta")])
def test_forced_invalid_output_not_selectable(setup,monkeypatch,status,value):
    t=tools(setup);t.direct_label(A,"vazão")
    r=setup[4]
    monkeypatch.setattr(r,"query",lambda *a,**k:{"status":status,"reason":"identity_uncertain","value":value})
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.call("property_at",P)
    assert not t.packets
    with pytest.raises(ValueError):t.finish(["p1"])

def test_mutation_between_query_and_final_selection(setup):
    raw,i,p,v,r,rows=setup;t=tools(setup)
    t.direct_label(A,"vazão");out=t.call("property_at",P)
    append(raw,"Registro novo.",1,"later");v.refresh()
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.finish([out["handle"]])
    assert not t.packets

def test_revision_change_during_query_not_selectable(setup,monkeypatch):
    raw,i,p,v,r,rows=setup;t=tools(setup);t.direct_label(A,"vazão")
    original=r.query
    def change(*a,**k):
        result=original(*a,**k);p.publish(SCOPE,25,rows);return result
    monkeypatch.setattr(r,"query",change)
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.call("property_at",P)
    assert not t.packets

def test_mixed_supported_and_withdrawn_aliases(setup):
    raw,i,p,v,r,rows=setup
    i.publish(SCOPE,25,pair("alpha","gamma",context="second",prefix="g"))
    _,view=RetainedIdentityRegistry(i).select(SCOPE,sequence=30)
    identity=view.resolve("alpha")
    assert identity["aliases"]==["gamma"] and identity["uncertain"]==["beta"]
    t=tools(setup);assert t.direct_label(A,"vazão")=="vazao"
    packet=t.finish([t.call("property_at",P)["handle"]])[0]
    assert packet["data"]["status"]=="unresolved" and packet["data"]["value"] is None
    rows=rows+[record(raw,"gamma","vazão","baixa",6,"g")]
    p.publish(SCOPE,26,rows);v.refresh()
    t=tools(setup)
    with pytest.raises(ValueError,match="ambiguous_vocabulary"):t.direct_label(A,"vazão")
    with pytest.raises(ValueError,match="partial_lexical_inference_blocked"):t.call("property_at",P)
    assert not t.packets
