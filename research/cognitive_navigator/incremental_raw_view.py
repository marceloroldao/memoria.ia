"""Opt-in suffix refresh of verified temporal metadata, single trusted writer.

Read canonical raw suffix only. Copy affected scope maps and merge touched
postings before publication. No raw writes, no background refresh, no
concurrent-reader/writer or externally mutable store guarantees.
"""
from heapq import merge
from types import MappingProxyType
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .temporal_raw_view import TemporalRawView,StaleRawView,stamp
from .property_witnesses import MAX_OBSERVATIONS

class IncrementalRawView(TemporalRawView):
    def __init__(self,raw):
        super().__init__(raw)
        self._last_id=raw.observation_id_at(self._stamp[0]-1) if self._stamp[0] else None
        self._ids=frozenset(oid for _,by_id,_,_ in self._scopes.values() for oid in by_id)
        if len(self._ids)!=self._stamp[0]:raise ValueError("incomplete initial view")
        self.assert_fresh()

    def refresh(self):
        return self._refresh()

    def _refresh(self,verify_suffix=None):
        # Private trusted-host callback sees canonical suffix read from raw,
        # never caller-provided envelopes. Validate before staging changes.
        old=self._stamp;target=stamp(self.raw)
        if target==old:
            if verify_suffix is not None:verify_suffix((),target)
            return {"added":0,"raw_reads":0,"affected_scopes":0}
        old_count=old[0];count,last,durable=target
        added=count-old_count
        # CompactObservationStore writes one durable batch per new envelope.
        # No accepted in-place edits or skipped transactions.
        if added<=0 or count>MAX_OBSERVATIONS or last-old[1]!=added or durable<last:
            raise StaleRawView("unsupported raw change")
        if old_count and self.raw.observation_id_at(old_count-1)!=self._last_id:
            raise StaleRawView("raw prefix boundary changed")
        suffix=self.raw.ordered_from(old_count)
        if len(suffix)!=added:raise StaleRawView("incomplete raw suffix")
        if verify_suffix is not None:verify_suffix(suffix,target)
        scopes={};ids=set()
        for e in suffix:
            oid=e["observation_id"];event=e["event"];scope=e["provenance"].get("hierarchy_id")
            if oid in self._ids or oid in ids:raise ValueError("duplicate suffix observation")
            if not isinstance(scope,str) or not scope or scope.strip()!=scope:raise ValueError("invalid raw hierarchy")
            ids.add(oid)
            if scope not in scopes:scopes[scope]=StructuralTrajectoryIndex()
            scopes[scope].ingest_addresses(event["trail"],hierarchy_id=scope,source_id=event["source_id"],
                sequence=event["sequence"],observation_id=oid)
        staged=dict(self._scopes)
        for scope,idx in scopes.items():
            old_rows,old_ids,old_postings,old_seqs=staged.get(scope,({}, {}, {}, ()))
            rows=dict(old_rows);by_id=dict(old_ids);postings=dict(old_postings);delta={};seqs=[]
            for t in idx.snapshot():
                if t.trajectory_id in rows or t.observation_id in by_id:raise ValueError("duplicate trajectory")
                rows[t.trajectory_id]=t;by_id[t.observation_id]=t;seqs.append(t.sequence)
                for address in set(t.addresses):delta.setdefault(address,[]).append((t.sequence,t.trajectory_id))
            for a,items in delta.items():postings[a]=tuple(merge(postings.get(a,()),sorted(items)))
            staged[scope]=(MappingProxyType(rows),MappingProxyType(by_id),MappingProxyType(postings),
                           tuple(merge(old_seqs,sorted(seqs))))
        last_id=self.raw.observation_id_at(count-1)
        if last_id!=suffix[-1]["observation_id"] or stamp(self.raw)!=target:
            raise StaleRawView("raw changed during refresh")
        # All validation completed; publish as one host operation. Failed
        # validation leaves old view stale, never a partially refreshed view.
        self._scopes=staged;self._ids=self._ids|ids;self._last_id=last_id;self._stamp=target
        return {"added":added,"raw_reads":len(suffix),"affected_scopes":len(scopes)}
