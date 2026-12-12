"""M9.0: isolated native BDR checkpoint contract for experimental MCN state."""
import hashlib
import json
import os
from pathlib import Path
from bdr.atomic import AtomicBDR, Operation, DurabilityMode

FORMAT="mcn:state:v1"
HEAD=FORMAT+":head"

def canonical(state):
    return json.dumps(state,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

class CheckpointError(RuntimeError):
    pass

class StateStore:
    """Dedicated single-writer scratch root; no production adapter or fallback."""
    def __init__(self,root):
        root=Path(root)
        root.mkdir(parents=True,exist_ok=True)
        lib=os.environ.get("BDR_ATOMIC_LIBRARY")
        if not lib or not Path(lib).is_file():
            raise CheckpointError("explicit native library required")
        self.db=AtomicBDR.open(root,library_path=lib)
        if self.db._lib.bdr_atomic_c_abi_version()!=2:
            self.db.close()
            raise CheckpointError("expected native ABI 2")
    def __enter__(self):
        return self
    def __exit__(self,*exc):
        self.db.close()
    @staticmethod
    def key(cursor):
        return FORMAT+":step:"+str(cursor)
    def load(self):
        head=self.db.get(HEAD)
        last=self.db.last_sequence()
        if head is None:
            if last!=0:
                raise CheckpointError("missing head")
            return None
        try:
            meta=json.loads(head)
            if canonical(meta)!=head or set(meta)!={"cursor","sha256","run_id","format"} or meta["format"]!=FORMAT:
                raise CheckpointError("invalid head")
            cursor=meta["cursor"]
            if type(cursor)!=int or not 0<=cursor<=48:
                raise CheckpointError("invalid cursor")
            if last!=cursor+1 or self.db.durable_sequence()!=last:
                raise CheckpointError("native sequence/durability mismatch")
            raw=self.db.get(self.key(cursor))
            if raw is None or digest(raw)!=meta["sha256"]:
                raise CheckpointError("checkpoint digest mismatch")
            state=json.loads(raw)
            if canonical(state)!=raw or state["cursor"]!=cursor or state["run_id"]!=meta["run_id"] or state["format"]!=FORMAT:
                raise CheckpointError("checkpoint identity mismatch")
            return state
        except (ValueError,TypeError,KeyError) as exc:
            raise CheckpointError("invalid checkpoint encoding") from exc
    def save(self,state):
        raw=canonical(state)
        cursor=state["cursor"]
        if state["format"]!=FORMAT or type(cursor)!=int or not 0<=cursor<=48:
            raise CheckpointError("invalid state format/cursor")
        old=self.load()
        if old is not None:
            if old["run_id"]!=state["run_id"]:
                raise CheckpointError("run identity mismatch")
            if old["cursor"]==cursor:
                if canonical(old)!=raw:
                    raise CheckpointError("conflicting duplicate")
                return False
            if cursor!=old["cursor"]+1:
                raise CheckpointError("nonconsecutive cursor")
        elif cursor!=0:
            raise CheckpointError("initial checkpoint required")
        if self.db.get(self.key(cursor)) is not None:
            raise CheckpointError("unexpected existing checkpoint")
        head=canonical(dict(cursor=cursor,sha256=digest(raw),run_id=state["run_id"],format=FORMAT))
        receipt=self.db.write_batch([Operation.put(self.key(cursor),raw),Operation.put(HEAD,head)],durability=DurabilityMode.BATCH_SYNC)
        if not receipt.durable or receipt.operations!=2 or receipt.sequence!=cursor+1 or self.db.durable_sequence()!=receipt.sequence:
            raise CheckpointError("durable atomic ACK required")
        return True
