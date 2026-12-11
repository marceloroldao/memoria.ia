from types import SimpleNamespace
import pytest
from research.cognitive_navigator.identity_r7 import ConservativeIdentityView,TemporalIdentityRegistry
from research.cognitive_navigator.identity_retention import HistoricalIdentityView,RetainedIdentityRegistry,HistoryLimit
from research.cognitive_navigator.bench_identity_r6 import pair
from research.cognitive_navigator.scale_m2 import SCOPE
from memoria_resolutiva.bdr_store import native_bdr_available

def test_withdrawal_is_not_identity_or_nonidentity():
    prev=ConservativeIdentityView(pair("alpha","beta"),SCOPE)
    current=ConservativeIdentityView([],SCOPE)
    r=SimpleNamespace(revision_id="r1",sequence=1)
    out=HistoricalIdentityView(current,[(r,prev)]).resolve("alpha")
    assert out["aliases"]==[] and out["uncertain"]==["beta"]
    assert out["retired_indications"][0]["admitted_evidence_ids"]==["e-0","e-1","e-2","e-3"]
    assert HistoricalIdentityView(current,[(r,prev)]).resolve("gamma")["uncertain"]==[]

def test_no_transitive_or_foreign_history():
    prev=ConservativeIdentityView(pair("alpha","beta")+pair("beta","gamma",context="other",prefix="other"),SCOPE)
    current=ConservativeIdentityView([],SCOPE)
    r=SimpleNamespace(revision_id="r1",sequence=1)
    assert HistoricalIdentityView(current,[(r,prev)]).resolve("alpha")["uncertain"]==["beta"]
    with pytest.raises(ValueError,match="foreign"):HistoricalIdentityView(current,[(r,ConservativeIdentityView([],"foreign"))])

def test_prefix_and_cap_native(tmp_path):
    if not native_bdr_available():pytest.skip("native BDR unavailable")
    reg=TemporalIdentityRegistry(tmp_path)
    r1=reg.publish(SCOPE,10,[])
    r2=reg.publish(SCOPE,20,pair("alpha","beta"))
    r3=reg.publish(SCOPE,30,[])
    reg=TemporalIdentityRegistry(tmp_path)
    a=RetainedIdentityRegistry(reg)
    assert a.select(SCOPE,revision_id=r1.revision_id)[1].resolve("alpha")["uncertain"]==[]
    assert a.select(SCOPE,sequence=20)[1].resolve("alpha")["aliases"]==["beta"]
    assert a.select(SCOPE)[1].resolve("alpha")["uncertain"]==["beta"]
    with pytest.raises(HistoryLimit):RetainedIdentityRegistry(reg,max_history=2).select(SCOPE)
    assert RetainedIdentityRegistry(reg,max_history=1).select(SCOPE,sequence=10)[0]==r1
