import json
import os
import pytest
from research.cognitive_navigator.persistent_postings import PersistentPostings,ReopenedTextNavigator,payload_for
from research.cognitive_navigator.bench_postings import corpus,reference,SCOPE
from memoria_resolutiva.bdr_store import native_bdr_available

@pytest.mark.parametrize("backend",["sqlite","bdr"])
def test_reopen_exact_scope_stale_idempotence(tmp_path,backend):
    if backend=="bdr" and not native_bdr_available():
        if os.getenv("MCN_REQUIRE_BDR")=="1": pytest.fail("native required")
        pytest.skip("native unavailable")
    idx=corpus(100)
    p=PersistentPostings(tmp_path,backend=backend)
    original,size=p.build(idx,SCOPE)
    before=p.pointer.read_bytes()
    p.build(idx,SCOPE)
    assert p.pointer.read_bytes()==before
    fresh=PersistentPostings(tmp_path,backend=backend)
    reopened=fresh.reopen(idx,SCOPE)
    assert payload_for(reopened)==payload_for(original)
    assert fresh.persistence.last_backend==backend
    nav=ReopenedTextNavigator(idx,hierarchy_id=SCOPE,postings=reopened)
    for q in ([1],[100050],[999999],[100050,100040]):
        assert nav.locate(q)==reference(idx,q)
    assert p.pointer.read_bytes()==before
    with pytest.raises(ValueError,match="stale or unauthorized"):
        fresh.reopen(idx,"other")
    idx.ingest_addresses([100050,123],hierarchy_id=SCOPE,source_id="new",sequence=999,observation_id="new")
    with pytest.raises(ValueError,match="stale or unauthorized"):
        fresh.reopen(idx,SCOPE)

def test_corrupt_receipt_rejected(tmp_path):
    idx=corpus(10)
    p=PersistentPostings(tmp_path,backend="sqlite")
    p.build(idx,SCOPE)
    manifest=json.loads(p.pointer.read_text())
    manifest["receipt"]["sha256"]="0"*64
    p.pointer.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="receipt"):
        p.reopen(idx,SCOPE)

def test_missing_membership_rejected_even_with_valid_hash(tmp_path):
    idx=corpus(10)
    p=PersistentPostings(tmp_path,backend="sqlite")
    obj,_=p.build(idx,SCOPE)
    data=json.loads(payload_for(obj))
    data["postings"].pop()
    receipt=p.persistence.store_bytes(json.dumps(data).encode())
    manifest=json.loads(p.pointer.read_text())
    manifest["receipt"]=receipt.as_dict()
    p.pointer.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="incomplete"):
        p.reopen(idx,SCOPE)
