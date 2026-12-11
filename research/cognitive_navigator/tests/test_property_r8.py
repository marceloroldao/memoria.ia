import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.property_r8 import PropertyRegistry,canonical,token
from research.cognitive_navigator.bench_property_r8 import row
from research.cognitive_navigator.scale_m2 import SCOPE

def test_canonical_idempotent_and_conflict():
    a=row("alpha","codigo","azul","a")
    b=row("beta","peso","leve","b")
    assert canonical([b,a,a])==[a,b]
    with pytest.raises(ValueError,match="conflicting"):canonical([a,{**a,"value":"verde"}])
    with pytest.raises(ValueError):token("two words")

def test_native_history_scope(tmp_path):
    if not native_bdr_available():pytest.skip("native BDR unavailable")
    p=PropertyRegistry(tmp_path)
    a=row("alpha","codigo","azul","a")
    r=p.publish(SCOPE,10,[a])
    assert p.publish(SCOPE,10,[a])==r
    with pytest.raises(ValueError):p.publish(SCOPE,9,[])
    with pytest.raises(ValueError):p.publish(SCOPE,10,[])
    with pytest.raises(ValueError):p.publish(SCOPE,11,[{**a,"hierarchy":"foreign"}])
    p.publish(SCOPE,20,[])
    p.publish("foreign",99,[{**a,"hierarchy":"foreign"}])
    p=PropertyRegistry(tmp_path)
    assert p.select(SCOPE,15)==(r,[a])
    assert p.select(SCOPE,20)[1]==[]
    assert p.select(SCOPE,9)==(None,None)
