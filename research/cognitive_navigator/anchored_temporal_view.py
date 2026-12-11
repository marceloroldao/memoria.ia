"""Trusted-host authenticated checkpoint with verified suffix replay.

HMAC authenticates the host's prior strict audit receipt, not arbitrary disk
contents. Fast restore assumes the committed journal prefix is immutable and
native transactions are durable. Strict audit detects changed old payloads.
"""
import hashlib
import hmac
from time import monotonic
from .committed_observations import CommittedObservationStore,advance
from .persisted_temporal_view import PersistedTemporalView,decode_checkpoint
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import stamp,StaleRawView
from .property_witnesses import MAX_OBSERVATIONS
from .m1 import canonical_json

FORMAT="mcn-host-anchored-checkpoint-v1"

def sign(key,body):
    if not isinstance(key,bytes) or len(key)<32:raise ValueError("trusted key required")
    return hmac.new(key,canonical_json(body).encode(),hashlib.sha256).hexdigest()

class AnchoredTemporalView:
    def __init__(self,root,key):
        self.checkpoints=PersistedTemporalView(root)
        self._key=key
        sign(key,{})

    def seal(self,raw,view):
        if not isinstance(raw,CommittedObservationStore) or view.raw is not raw:raise ValueError("committed raw session required")
        receipt,size=self.checkpoints.save(view)
        # Independent strict coverage and full chain audit before signing.
        self.checkpoints.reopen(raw,receipt)
        raw.audit_chain()
        view.assert_fresh()
        count=raw.count
        body={"format":FORMAT,"receipt":receipt.as_dict(),"stamp":list(stamp(raw)),
              "head":raw.commitment.hex(),"boundary":raw.observation_id_at(count-1) if count else None}
        return {"body":body,"hmac":sign(self._key,body)},size

    def reopen(self,raw,anchor):
        if not isinstance(raw,CommittedObservationStore):raise ValueError("committed raw required")
        started=monotonic()
        if set(anchor)!={"body","hmac"} or not isinstance(anchor["hmac"],str) or not hmac.compare_digest(sign(self._key,anchor["body"]),anchor["hmac"]):
            raise ValueError("untrusted checkpoint anchor")
        body=anchor["body"]
        if set(body)!={"format","receipt","stamp","head","boundary"} or body["format"]!=FORMAT:raise ValueError("anchor format")
        old=tuple(body["stamp"]);target=stamp(raw)
        if len(old)!=3 or any(type(x) is not int or x<0 for x in old):raise ValueError("anchor coordinates")
        count=old[0];delta=target[0]-count
        if delta<0 or target[0]>MAX_OBSERVATIONS or target[1]-old[1]!=delta or target[2]<target[1]:
            raise StaleRawView("incompatible journal extension")
        if count and raw.observation_id_at(count-1)!=body["boundary"]:raise StaleRawView("anchor boundary mismatch")
        payload=self.checkpoints.persistence.load_bytes(body["receipt"])
        scopes,all_ids=self.checkpoints._decode(payload,old)
        decode_ms=(monotonic()-started)*1000
        view=IncrementalRawView.__new__(IncrementalRawView)
        view.raw=raw;view._stamp=old;view._scopes=scopes;view._ids=frozenset(all_ids);view._last_id=body["boundary"]
        stats,raw_reads=self._replay(view,body,target)
        if stamp(raw)!=target or view._stamp!=target:raise StaleRawView("journal changed during restore")
        return view,{"raw_reads":raw_reads,"replayed":stats["added"],"decode_ms":decode_ms,
                     "suffix_ms":(monotonic()-started)*1000-decode_ms,"assurance":"trusted_immutable_prefix_not_full_audit"}

    def _verify_suffix(self,raw,body,suffix,target):
        head=bytes.fromhex(body["head"])
        if len(head)!=32:raise ValueError("anchor head")
        count=body["stamp"][0]
        if len(suffix)!=target[0]-count:raise StaleRawView("incomplete suffix")
        for j,e in enumerate(suffix,count):head=advance(head,j,e)
        if head!=raw.commitment or stamp(raw)!=target:raise StaleRawView("journal commitment mismatch")

    def _replay(self,view,body,target):
        suffix=view.raw.ordered_from(body["stamp"][0])
        self._verify_suffix(view.raw,body,suffix,target)
        stats=view.refresh()
        return stats,len(suffix)+stats["raw_reads"]
