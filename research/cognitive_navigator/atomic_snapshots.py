"""Experimental lossless BDR atomic snapshot storage; no core/native changes."""
import hashlib
import os
import zlib
from pathlib import Path
from threading import RLock
from memoria_resolutiva.structural_state_persistence import StateSnapshotReceipt
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex

MAX_BYTES=64*1024*1024
MARKER="mcn:snapshot:format"

def pack(raw):
    if not 0<len(raw)<=MAX_BYTES: raise ValueError("snapshot size")
    return hashlib.sha256(raw).digest()+zlib.compress(raw,6)

def unpack(frame):
    if not isinstance(frame,bytes) or not 32<len(frame)<=MAX_BYTES+65536:
        raise ValueError("snapshot frame size")
    try:
        d=zlib.decompressobj()
        raw=d.decompress(frame[32:],MAX_BYTES+1)
    except zlib.error as exc: raise ValueError("snapshot compression invalid") from exc
    if not 0<len(raw)<=MAX_BYTES or not d.eof or d.unconsumed_tail or d.unused_data:
        raise ValueError("snapshot frame invalid")
    if hashlib.sha256(raw).digest()!=frame[:32]:
        raise ValueError("snapshot checksum mismatch")
    return raw

class AtomicSnapshotPersistence:
    """Same logical receipt interface, new physical format in a separate root."""
    backend="bdr"
    last_backend=None
    def __init__(self,root,*,namespace):
        if not isinstance(namespace,str) or not namespace or namespace.strip()!=namespace:
            raise ValueError("invalid namespace")
        self.root=Path(root)
        self.namespace=namespace
        self.marker=("mcn-atomic-zlib-v1:"+namespace).encode()
    def _open(self):
        from memoria_resolutiva._bdr_native import Database
        self.root.mkdir(parents=True,exist_ok=True)
        db=Database(str(self.root))
        try:
            marker=db.get(MARKER)
            if marker is None:
                if db.size!=0 or db.last_sequence!=0: raise ValueError("unknown snapshot database")
            elif marker!=self.marker: raise ValueError("snapshot namespace mismatch")
            if db.durable_sequence<db.last_sequence: raise ValueError("unconfirmed snapshot durability")
            self.last_backend="bdr"
            return db,marker
        except BaseException:
            db.close();raise
    def store_bytes(self,payload):
        raw=bytes(payload);frame=pack(raw)
        digest=hashlib.sha256(raw).hexdigest()
        state_id=self.namespace+":"+digest
        db,marker=self._open()
        try:
            existing=db.get(state_id)
            if existing is not None:
                if unpack(existing)!=raw: raise ValueError("snapshot collision")
            else:
                entries=[(state_id,frame)]
                if marker is None: entries.append((MARKER,self.marker))
                seq=db.put_many(entries,True)
                if db.durable_sequence<seq: raise RuntimeError("snapshot durability not confirmed")
        finally: db.close()
        return StateSnapshotReceipt("bdr",state_id,digest)
    def load_bytes(self,receipt):
        if isinstance(receipt,StateSnapshotReceipt): receipt=receipt.as_dict()
        digest=receipt["sha256"];state_id=receipt["state_id"]
        if (receipt["backend"]!="bdr" or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest)
                or state_id!=self.namespace+":"+digest):
            raise ValueError("invalid snapshot receipt")
        db,marker=self._open()
        try:
            if marker is None: raise ValueError("snapshot absent")
            frame=db.get(state_id)
            if frame is None: raise ValueError("snapshot absent")
            raw=unpack(frame)
            if hashlib.sha256(raw).hexdigest()!=digest: raise ValueError("snapshot receipt checksum mismatch")
            return raw
        finally: db.close()

class AtomicTrajectoryRuntime(PersistentStructuralTrajectoryRuntimeV2):
    """Only constructor/persistence injection differs; inherit core replay and resolution.

    Source journal must be quiescent except for trusted sequential appends between
    syncs. New physical root; cannot open the legacy checkpoint directly.
    """
    def __init__(self,observations,root):
        self.observations=observations
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.pointer_path=self.root/"current.json"
        self.persistence=AtomicSnapshotPersistence(self.root/"persistence",namespace="structural-trajectory-runtime-v2")
        self._lock=RLock()
        self.index=StructuralTrajectoryIndex()
        self.cursor_count=0
        self.cursor_observation_id=None
        self.replayed_on_open=0
        self._load_if_present()
        self.replayed_on_open=self.sync()
    def _checkpoint(self):
        receipt=super()._checkpoint()
        fd=os.open(self.root,os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
        return receipt
