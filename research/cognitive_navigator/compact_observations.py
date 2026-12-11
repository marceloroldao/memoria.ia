"""Research-only native atomic observation journal, not a production format.

Uses BDR key-value atomic batches instead of byte-layer memory expansion.
Canonical event IDs and full envelope bytes remain identical to core intake.
"""
import hashlib
import json
import zlib
from pathlib import Path
from memoria_resolutiva.structural_observation import (
    StructuralObservationStore, STRUCTURAL_OBSERVATION_FORMAT, _normalize_event, _canonical_json,
)

MAX_BYTES=1<<20
MARKER="mcn:raw:v1:format"
COUNT="mcn:raw:v1:count"
PREFIX="mcn:raw:v1:"
def id_key(oid): return PREFIX+"id:"+oid
def seq_key(i): return PREFIX+"seq:"+str(i).zfill(16)

def encode(payload,compress):
    if not 0<len(payload)<=MAX_BYTES: raise ValueError("envelope size")
    encoded=zlib.compress(payload,6) if compress else payload
    return hashlib.sha256(payload).digest()+encoded

def decode(frame,compress):
    if not isinstance(frame,bytes) or not 32<len(frame)<=MAX_BYTES+1024:
        raise ValueError("invalid frame")
    digest,body=frame[:32],frame[32:]
    if compress:
        try:
            d=zlib.decompressobj()
            payload=d.decompress(body,MAX_BYTES+1)
            if len(payload)>MAX_BYTES or d.unconsumed_tail or not d.eof or d.unused_data:
                raise ValueError("invalid compressed frame")
        except zlib.error as exc: raise ValueError("invalid compressed frame") from exc
    else:
        payload=body
    if not 0<len(payload)<=MAX_BYTES or hashlib.sha256(payload).digest()!=digest:
        raise ValueError("envelope checksum mismatch")
    return payload

class CompactObservationStore:
    """One trusted writer, atomic payload + order + count, explicit native backend.

    No fallback. Not compatible with old JSONL receipts; compatible with canonical
    logical observation API. No automatic migration or access by the LLM.
    """
    backend="bdr"
    def __init__(self,root,*,compress=False):
        from memoria_resolutiva._bdr_native import Database
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.compress=bool(compress)
        self._marker=b"mcn-raw-zlib-v1" if compress else b"mcn-raw-plain-v1"
        self._db=Database(str(self.root))
        self._poisoned=False
        try:
            raw=self._db.get(COUNT)
            marker=self._db.get(MARKER)
            if raw is None:
                if marker is not None or self._db.size!=0 or self._db.last_sequence!=0:
                    raise ValueError("unknown or incomplete database")
                self._count=0
            else:
                if marker!=self._marker or not raw.isascii() or not raw.isdigit():
                    raise ValueError("format or count mismatch")
                self._count=int(raw)
                if not 1<=self._count<10**12 or self._db.size!=2*self._count+2:
                    raise ValueError("incomplete index")
                if self._db.durable_sequence<self._db.last_sequence:
                    raise ValueError("unconfirmed durable sequence")
        except BaseException:
            self.close()
            raise

    def _check(self):
        if self._db is None or self._poisoned:
            raise RuntimeError("closed or poisoned store; reopen required")

    @property
    def count(self):
        self._check()
        return self._count

    @property
    def last_sequence(self):
        self._check()
        return self._db.last_sequence

    @property
    def durable_sequence(self):
        self._check()
        return self._db.durable_sequence

    def append(self,event,*,provenance=None):
        self._check()
        normalized=_normalize_event(event)
        oid=StructuralObservationStore.observation_id(normalized)
        envelope={"format":STRUCTURAL_OBSERVATION_FORMAT,"observation_id":oid,
                  "event":normalized,"provenance":{} if provenance is None else provenance,
                  "semantic_projection":False}
        payload=_canonical_json(envelope)
        frame=encode(payload,self.compress)
        existing=self._db.get(id_key(oid))
        if existing is not None:
            if decode(existing,self.compress)!=payload:
                raise ValueError("same StructuralEvent arrived with conflicting provenance")
            return envelope,True
        entries=[(id_key(oid),frame),(seq_key(self._count),oid.encode("ascii")),
                 (COUNT,str(self._count+1).encode("ascii"))]
        if self._count==0: entries.append((MARKER,self._marker))
        try:
            seq=self._db.put_many(entries,True)
            if self._db.durable_sequence<seq:
                raise RuntimeError("durability not confirmed")
        except BaseException:
            self._poisoned=True
            raise
        self._count+=1
        return envelope,False

    def observation_id_at(self,i):
        self._check()
        if type(i) is not int or not 0<=i<self._count: raise IndexError(i)
        raw=self._db.get(seq_key(i))
        if raw is None: raise ValueError("missing sequence")
        oid=raw.decode("ascii")
        if not oid.startswith("structural-event:") or len(oid)!=57:
            raise ValueError("invalid sequence identity")
        return oid

    def get(self,oid):
        self._check()
        frame=self._db.get(id_key(oid))
        if frame is None: raise KeyError(oid)
        payload=decode(frame,self.compress)
        row=json.loads(payload)
        if (row.get("format")!=STRUCTURAL_OBSERVATION_FORMAT or row.get("observation_id")!=oid
                or StructuralObservationStore.observation_id(row["event"])!=oid or _canonical_json(row)!=payload):
            raise ValueError("observation identity mismatch")
        return row

    def ordered_from(self,offset=0):
        self._check()
        if type(offset) is not int or offset<0: raise ValueError("offset")
        return tuple(self.get(self.observation_id_at(i)) for i in range(offset,self._count))

    def close(self):
        if self._db is not None:
            try: self._db.close()
            finally: self._db=None

    def __enter__(self): return self
    def __exit__(self,*args): self.close()
