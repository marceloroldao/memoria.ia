import os
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from research.cognitive_navigator.atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime,pack,unpack
from research.cognitive_navigator.compact_observations import CompactObservationStore
from research.cognitive_navigator.scale_m2 import ingest

def require_native():
    if not native_bdr_available():
        if os.getenv("MCN_REQUIRE_BDR")=="1": pytest.fail("native required")
        pytest.skip("native unavailable")

def test_pack_checksum():
    raw=b"snapshot"*100
    frame=pack(raw)
    assert unpack(frame)==raw
    with pytest.raises(ValueError): unpack(frame+b"x")
    with pytest.raises(ValueError): unpack(bytes([frame[0]^1])+frame[1:])

def test_receipt_namespace_and_idempotence(tmp_path):
    require_native()
    p=AtomicSnapshotPersistence(tmp_path,namespace="a")
    receipt=p.store_bytes(b"snapshot")
    assert p.store_bytes(b"snapshot")==receipt and p.load_bytes(receipt)==b"snapshot"
    db,_=p._open()
    assert db.size==2 and db.last_sequence==db.durable_sequence==1
    db.close()
    with pytest.raises(ValueError,match="namespace"):
        AtomicSnapshotPersistence(tmp_path,namespace="b").store_bytes(b"snapshot")
    bad=receipt.as_dict();bad["sha256"]="0"*64
    with pytest.raises(ValueError,match="receipt"): p.load_bytes(bad)
    db,_=p._open()
    db.put_many([(receipt.state_id,b"bad")],True);db.close()
    with pytest.raises(ValueError): p.load_bytes(receipt)

def test_exact_trajectory_suffix_and_cold_reopen(tmp_path):
    require_native()
    with CompactObservationStore(tmp_path/"raw",compress=True) as raw:
        ingest(raw,"Registro Nex: Val1.",0)
        a=AtomicTrajectoryRuntime(raw,tmp_path/"atomic")
        b=PersistentStructuralTrajectoryRuntimeV2(raw,tmp_path/"legacy",backend="bdr",allow_fallback=False)
        assert a.snapshot_bytes()==b.snapshot_bytes()
        ingest(raw,"Registro Nex: Val2.",1)
        a=AtomicTrajectoryRuntime(raw,tmp_path/"atomic")
        b=PersistentStructuralTrajectoryRuntimeV2(raw,tmp_path/"legacy",backend="bdr",allow_fallback=False)
        assert a.replayed_on_open==b.replayed_on_open==1
        assert a.snapshot_bytes()==b.snapshot_bytes()
        before=a.pointer_path.read_bytes()
        c=AtomicTrajectoryRuntime(raw,tmp_path/"atomic")
        assert c.replayed_on_open==0 and c.snapshot_bytes()==a.snapshot_bytes()
        assert c.pointer_path.read_bytes()==before
