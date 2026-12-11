import pytest
from research.cognitive_navigator.identity_r6 import IdentityView,canonical_records
from research.cognitive_navigator.bench_identity_r6 import pair
from research.cognitive_navigator.scale_m2 import SCOPE

def test_r6_direct_no_transitive_and_scope():
    rows=pair("alpha","beta")+pair("beta","gamma",context="second",prefix="second")+pair("alpha","foreign",hierarchy="foreign",prefix="foreign")
    v=IdentityView(rows,SCOPE)
    assert v.resolve("alpha")["aliases"]==["beta"]
    assert v.resolve("beta")["aliases"]==["alpha","gamma"]
    assert v.resolve("alpha")==IdentityView(rows[::-1]+rows,SCOPE).resolve("alpha")

def test_same_lineage_and_candidate():
    assert IdentityView(pair("alpha","beta",same_lineage=True),SCOPE).resolve("alpha")["aliases"]==[]
    v=IdentityView(pair("alpha","beta",count=2),SCOPE).resolve("alpha")
    assert v["uncertain"]==["beta"] and v["proof"][0]["r6_state"]=="candidate"

def test_divergence_never_used_even_if_core_majority():
    rows=pair("alpha","beta")
    rows.append({**rows[0],"terminal":"different","lineage":"new","evidence_id":"new"})
    v=IdentityView(rows,SCOPE).resolve("alpha")
    assert v["proof"][0]["r6_state"]=="supported"
    assert v["aliases"]==[] and v["uncertain"]==["beta"]

def test_conflicting_record_and_caps():
    rows=pair("alpha","beta")
    with pytest.raises(ValueError,match="conflicting"):canonical_records(rows+[{**rows[0],"terminal":"different"}])
    with pytest.raises(ValueError,match="bucket"):IdentityView([{**rows[0],"evidence_id":str(i)} for i in range(9)],SCOPE)
