import os
import subprocess
import sys
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.structural_observation import StructuralObservationStore
from research.cognitive_navigator.compact_observations import CompactObservationStore,encode,decode,id_key
from research.cognitive_navigator.scale_m2 import ingest

def require_native():
    if not native_bdr_available():
        if os.getenv("MCN_REQUIRE_BDR")=="1": pytest.fail("native required")
        pytest.skip("native unavailable")

@pytest.mark.parametrize("compress",[False,True])
def test_atomic_canonical_reopen_and_conflict(tmp_path,compress):
    require_native()
    standard=StructuralObservationStore(tmp_path/"reference",backend="bdr",allow_fallback=False)
    texts=["Registro Nex: Val12.","Registro Nex: Val23.","Registro Outro: Val34."]
    ids=[ingest(standard,t,i) for i,t in enumerate(texts)]
    expected=standard.ordered_from(0)
    root=tmp_path/"compact"
    with CompactObservationStore(root,compress=compress) as store:
        assert [ingest(store,t,i) for i,t in enumerate(texts)]==ids
        seq=store.last_sequence
        assert seq==store.durable_sequence
        assert ingest(store,texts[0],0)==ids[0] and store.last_sequence==seq
        with pytest.raises(ValueError,match="conflicting provenance"):
            store.append(expected[0]["event"],provenance={"other":"value"})
    with CompactObservationStore(root,compress=compress) as store:
        assert store.ordered_from(0)==expected
        assert store.ordered_from(1)==expected[1:]
    with pytest.raises(ValueError,match="format"):
        CompactObservationStore(root,compress=not compress)

@pytest.mark.parametrize("compress",[False,True])
def test_checksum_and_trailing_frame(compress):
    data=b"test payload"*10
    frame=encode(data,compress)
    assert decode(frame,compress)==data
    with pytest.raises(ValueError): decode(bytes([frame[0]^1])+frame[1:],compress)
    with pytest.raises(ValueError): decode(frame+b"x",compress)

def test_abrupt_process_exit_after_durable_ack(tmp_path):
    require_native()
    root=tmp_path/"crash"
    code="""import os,sys
from research.cognitive_navigator.compact_observations import CompactObservationStore
from research.cognitive_navigator.scale_m2 import ingest
s=CompactObservationStore(sys.argv[1],compress=True)
for i in range(12):
    ingest(s,'Registro '+str(i),i)
assert s.durable_sequence==s.last_sequence
os._exit(0)
"""
    subprocess.run([sys.executable,"-c",code,str(root)],check=True,timeout=30)
    with CompactObservationStore(root,compress=True) as store:
        assert store.count==12
        assert [r["provenance"]["source_text"] for r in store.ordered_from(0)]==["Registro "+str(i) for i in range(12)]
        assert store.last_sequence==store.durable_sequence

def test_native_corrupt_payload_fails_closed(tmp_path):
    require_native()
    with CompactObservationStore(tmp_path,compress=True) as store:
        oid=ingest(store,"Registro Nex: Val.",0)
        store._db.put_many([(id_key(oid),b"corrupt")],True)
        with pytest.raises(ValueError): store.get(oid)
