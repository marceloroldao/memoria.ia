"""Compact native BDR checkpoint of the verified temporal metadata view.

Strict cold reopen reads ALL canonical raw envelopes to authenticate coverage.
It restores persisted postings instead of regenerating them, but does not
claim sublinear startup. Explicit trusted receipt; no current pointer or GC.
"""
import json
from types import MappingProxyType
from time import monotonic
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectory, _stable_id, _collapse_immediate
from .m1 import canonical_json
from .atomic_snapshots import AtomicSnapshotPersistence
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import stamp,StaleRawView
from .property_witnesses import MAX_OBSERVATIONS

FORMAT="mcn-temporal-metadata-v1"

def encode_view(view):
    view.assert_fresh()
    scopes=[]
    for hierarchy,(rows,_,postings,_) in sorted(view._scopes.items()):
        ordered=sorted(rows.values(),key=lambda t:t.trajectory_id)
        ordinal={t.trajectory_id:i for i,t in enumerate(ordered)}
        scopes.append([hierarchy,[[t.trajectory_id,t.observation_id,t.source_id,t.sequence,list(t.addresses)] for t in ordered],
                       [[a,[ordinal[tid] for _,tid in p]] for a,p in sorted(postings.items())]])
    return canonical_json({"format":FORMAT,"stamp":list(view._stamp),"scopes":scopes}).encode()

class PersistedTemporalView:
    def __init__(self,root):
        self.persistence=AtomicSnapshotPersistence(root,namespace=FORMAT)
    def _encode(self,view):return encode_view(view)
    def _decode(self,payload,target):return decode_checkpoint(payload,target)
    def save(self,view):
        payload=self._encode(view)
        receipt=self.persistence.store_bytes(payload)
        view.assert_fresh()
        return receipt,len(payload)
    def reopen(self,raw,receipt):
        started=monotonic()
        target=stamp(raw)
        if target[0]>MAX_OBSERVATIONS:raise ValueError("raw snapshot cap")
        payload=self.persistence.load_bytes(receipt)
        scopes,all_ids=self._decode(payload,target)
        decode_ms=(monotonic()-started)*1000
        # Authenticate every raw occurrence, including hierarchy/provenance not
        # encoded in observation identity. Check completeness, not just digest.
        # Stream raw envelopes so no full source-text collection is retained.
        seen=set()
        for k in range(target[0]):
            oid=raw.observation_id_at(k)
            e=raw.get(oid);event=e["event"];t=all_ids.get(oid)
            if (t is None or oid in seen or t.hierarchy_id!=e["provenance"].get("hierarchy_id")
                or t.source_id!=event["source_id"] or t.sequence!=event["sequence"]
                or t.addresses!=_collapse_immediate(event["trail"])):
                raise ValueError("checkpoint raw occurrence mismatch")
            seen.add(oid)
        if seen!=set(all_ids) or stamp(raw)!=target:raise StaleRawView("raw changed during verification")
        view=IncrementalRawView.__new__(IncrementalRawView)
        view.raw=raw;view._stamp=target;view._scopes=scopes;view._ids=frozenset(all_ids)
        view._last_id=raw.observation_id_at(target[0]-1) if target[0] else None
        view.assert_fresh()
        return view,{"raw_reads":len(seen),"decode_ms":decode_ms,"verification_ms":(monotonic()-started)*1000-decode_ms,
                     "serialized_bytes":len(payload)}


def decode_checkpoint(payload,target):
    obj=json.loads(payload)
    if set(obj)!={"format","stamp","scopes"} or obj["format"]!=FORMAT or obj["stamp"]!=list(target):
        raise StaleRawView("checkpoint raw stamp mismatch")
    if canonical_json(obj).encode()!=payload:raise ValueError("noncanonical checkpoint")
    return validate_scopes(obj["scopes"],target)

def validate_scopes(entries_by_scope,target):
    scopes={};all_ids={}
    for hierarchy,entries,postings in entries_by_scope:
        if not isinstance(hierarchy,str) or not hierarchy or hierarchy.strip()!=hierarchy or hierarchy in scopes:
            raise ValueError("invalid checkpoint scope")
        rows={};by_id={};ordered=[]
        for tid,oid,source,seq,addresses in entries:
            if not all(isinstance(s,str) and s and s.strip()==s for s in (tid,oid,source)):
                raise ValueError("invalid trajectory metadata")
            if type(seq) is not int or seq<0 or not addresses or any(type(a) is not int or not 0<=a<2**64 for a in addresses):
                raise ValueError("invalid trajectory coordinates")
            trail=tuple(addresses)
            if trail!=_collapse_immediate(trail) or tid!=_stable_id(hierarchy_id=hierarchy,source_id=source,sequence=seq,observation_id=oid,addresses=trail):
                raise ValueError("noncanonical trajectory")
            if tid in rows or oid in all_ids:raise ValueError("duplicate checkpoint identity")
            t=StructuralTrajectory(tid,hierarchy,source,seq,trail,oid)
            rows[tid]=t;by_id[oid]=t;all_ids[oid]=t;ordered.append(t)
        if not rows or list(rows)!=sorted(rows):raise ValueError("noncanonical row order")
        decoded={};total=0
        for addr,ordinals in postings:
            if type(addr) is not int or addr<0 or addr in decoded or not ordinals:
                raise ValueError("invalid posting")
            if any(type(i) is not int or not 0<=i<len(ordered) for i in ordinals) or len(set(ordinals))!=len(ordinals):
                raise ValueError("invalid posting ordinal")
            items=tuple((ordered[i].sequence,ordered[i].trajectory_id) for i in ordinals)
            if items!=tuple(sorted(items)) or any(addr not in ordered[i].addresses for i in ordinals):
                raise ValueError("noncanonical posting membership")
            decoded[addr]=items;total+=len(items)
        if list(decoded)!=sorted(decoded) or total!=sum(len(set(t.addresses)) for t in ordered):
            raise ValueError("incomplete postings")
        scopes[hierarchy]=(MappingProxyType(rows),MappingProxyType(by_id),MappingProxyType(decoded),
                           tuple(sorted(t.sequence for t in ordered)))
    if list(scopes)!=sorted(scopes) or len(all_ids)!=target[0]:raise ValueError("incomplete checkpoint")
    return scopes,all_ids
