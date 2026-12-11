import os
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.structural_observation import StructuralObservationStore
from research.cognitive_navigator.ingest_session import measured_store
from research.cognitive_navigator.scale_m2 import ingest

def require_native():
    if not native_bdr_available():
        if os.getenv("MCN_REQUIRE_BDR")=="1": pytest.fail("native required")
        pytest.skip("native unavailable")

def test_reused_session_matches_canonical_production(tmp_path):
    require_native()
    standard=StructuralObservationStore(tmp_path/"original",backend="bdr",allow_fallback=False)
    experimental=measured_store(tmp_path/"session",reuse=True)
    texts=["Registro Nex01: Val12.","Registro Nex02: Val23.","Registro Nex01: Val34."]
    original=[ingest(standard,t,i) for i,t in enumerate(texts)]
    with experimental.persistence.session():
        got=[ingest(experimental,t,i) for i,t in enumerate(texts)]
        before=experimental.index_path.read_bytes()
        assert ingest(experimental,texts[0],0)==got[0]
        assert experimental.index_path.read_bytes()==before
        assert experimental.ordered_from(0)[0]["observation_id"]==got[0]
        with pytest.raises(RuntimeError,match="nested"):
            with experimental.persistence.session(): pass
    assert got==original
    assert experimental.persistence.metrics()["counts"]["open"]==1
    assert experimental.index_path.read_bytes()==standard.index_path.read_bytes()
    reopened=StructuralObservationStore(tmp_path/"session",backend="bdr",allow_fallback=False)
    assert reopened.ordered_from(0)==standard.ordered_from(0)
    with pytest.raises(RuntimeError,match="explicit"):
        ingest(experimental,"New value",3)

def test_close_on_exception_preserves_acknowledged_rows(tmp_path):
    require_native()
    raw=measured_store(tmp_path,reuse=True)
    with pytest.raises(RuntimeError,match="simulated"):
        with raw.persistence.session():
            oid=ingest(raw,"Registro Nex: Val.",0)
            raise RuntimeError("simulated host exception")
    assert raw.persistence.metrics()["counts"]["close"]==1
    cold=StructuralObservationStore(tmp_path,backend="bdr",allow_fallback=False)
    assert cold.count==1 and cold.get(oid)["observation_id"]==oid
