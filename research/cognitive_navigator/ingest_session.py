"""Research-only single-writer BDR session reuse with unchanged per-record durability."""
from collections import Counter
from contextlib import contextmanager
import hashlib
from time import perf_counter_ns
from memoria_resolutiva.structural_observation import (
    StructuralObservationPersistence, StructuralObservationReceipt, StructuralObservationStore,
)
from memoria_resolutiva.bdr_store import BDRPolicy, BDRResolutiveMemory

class MeasuredPersistence(StructuralObservationPersistence):
    """Explicit BDR only. Preserve receipts and content addressing; no deferred sync.

    One active session, one trusted writer. Host must exit session before cold
    reopen or constructing other stores. This is not a concurrent service.
    """
    def __init__(self,root,*,reuse=False):
        super().__init__(root,backend="bdr",allow_fallback=False)
        self.reuse=reuse
        self._active=None
        self._entered=False
        self.totals_ns=Counter()
        self.counts=Counter()

    def _time(self,name,fn,*args):
        start=perf_counter_ns()
        try: return fn(*args)
        finally:
            self.totals_ns[name]+=perf_counter_ns()-start
            self.counts[name]+=1

    def _new(self):
        store=self._time("open",BDRResolutiveMemory,self.root)
        assert store.policy==BDRPolicy() and store.policy.sync_every_memories==1
        self.last_backend="bdr"
        return store

    @contextmanager
    def session(self):
        if self._entered: raise RuntimeError("nested session")
        self._entered=True
        try:
            if self.reuse: self._active=self._new()
            yield self
        finally:
            try:
                if self._active is not None: self._time("close",self._active.close)
            finally:
                self._active=None;self._entered=False

    @contextmanager
    def _handle(self):
        if not self._entered: raise RuntimeError("explicit session required")
        if self._active is not None:
            yield self._active
        else:
            store=self._new()
            try: yield store
            finally: self._time("close",store.close)

    def store(self,payload):
        digest=hashlib.sha256(payload).hexdigest()
        state_id="structural-observation:"+digest
        with self._handle() as store:
            try: existing=self._time("lookup",store.reconstruct,state_id)
            except KeyError: existing=None
            if existing is None: self._time("add_durable",store.add,state_id,payload)
            elif existing!=payload: raise ValueError("structural observation content-address collision")
        return StructuralObservationReceipt("bdr",state_id,digest)

    def load(self,receipt):
        backend,state_id,expected=self._receipt_parts(receipt)
        if backend!="bdr": raise ValueError("wrong backend")
        with self._handle() as store:
            payload=self._time("lookup",store.reconstruct,state_id)
        if hashlib.sha256(payload).hexdigest()!=expected:
            raise ValueError("structural observation persistence checksum mismatch")
        return payload

    def load_many(self,receipts):
        # Used only if caller reads within session. Avoid a second native handle.
        return tuple(self.load(r) for r in receipts)

    def metrics(self):
        return {"counts":dict(self.counts),"times_ms":{k:v/1e6 for k,v in self.totals_ns.items()}}

def measured_store(root,*,reuse):
    raw=StructuralObservationStore(root,backend="bdr",allow_fallback=False)
    raw.persistence=MeasuredPersistence(raw.persistence.root,reuse=reuse)
    return raw
