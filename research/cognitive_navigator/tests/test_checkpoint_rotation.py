import os
import subprocess
import sys
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.committed_observations import CommittedObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView
from research.cognitive_navigator.temporal_raw_view import TemporalRawView
from research.cognitive_navigator.rotating_checkpoints import Rotation,atomic_file

pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")
KEY=b"k"*32

def test_rotation_explicit_fallback_rollback_and_unowned(tmp_path):
    r=Rotation(tmp_path/"index",KEY)
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro alpha.",1,"a");v=IncrementalRawView(raw)
        first=r.publish(raw,v);old=r.manifest.read_bytes()
        append(raw,"Registro beta.",2,"b");v.refresh();second=r.publish(raw,v,floor=first["floor"])
        # Restoring older valid signed manifest is detected by external floor.
        current=r.manifest.read_bytes();atomic_file(r.manifest,old)
        with pytest.raises(ValueError,match="rollback"):r.recover(raw,floor=second["floor"])
        atomic_file(r.manifest,current)
        # Unknown directory is not deleted by GC.
        unowned=r.root/"generation-0000000000000099-0123456789abcdef0123456789abcdef";unowned.mkdir()
        assert unowned.name in r.prune()["unowned"] and unowned.exists()
        state,_=r._state()
        # Remove only synthetic checkpoint payload for explicit fallback test.
        import shutil
        shutil.rmtree(r.root/state["current"]["directory"]/"bdr")
        with pytest.raises(ValueError):r.recover(raw,floor=second["floor"])
        prev,stats=r.recover(raw,floor=second["floor"],previous=True)
        assert stats["explicit_fallback"] and stats["raw_reads"]==1 and prev._scopes==TemporalRawView(raw)._scopes

@pytest.mark.parametrize("phase,expected",[("before_publish",1),("after_publish",2)])
def test_process_exit_publication_boundaries(tmp_path,phase,expected):
    r=Rotation(tmp_path/"index",KEY)
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        append(raw,"Registro alpha.",1,"a");r.publish(raw,IncrementalRawView(raw))
    code="""import os,sys
from pathlib import Path
from research.cognitive_navigator.committed_observations import CommittedObservationStore
from research.cognitive_navigator.bench_property_witnesses import append
from research.cognitive_navigator.incremental_raw_view import IncrementalRawView
from research.cognitive_navigator.rotating_checkpoints import Rotation
p=Path(sys.argv[1]);r=Rotation(p/'index',b'k'*32)
with CommittedObservationStore(p/'raw',compress=True) as raw:
    append(raw,'Registro beta.',2,'b')
    def crash(phase):
        if phase==sys.argv[2]:os._exit(19)
    r.publish(raw,IncrementalRawView(raw),hook=crash)
"""
    proc=subprocess.run([sys.executable,"-c",code,str(tmp_path),phase])
    assert proc.returncode==19
    r=Rotation(tmp_path/"index",KEY)
    with CommittedObservationStore(tmp_path/"raw",compress=True) as raw:
        assert raw.count==2 and raw.audit_chain()==2
        v,stats=r.recover(raw)
        assert stats["manifest_generation"]==expected and v._scopes==TemporalRawView(raw)._scopes
        r.prune()
        assert len([p for p in r.root.iterdir() if p.is_dir()])==expected
