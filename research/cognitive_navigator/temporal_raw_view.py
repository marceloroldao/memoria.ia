"""Reusable verified metadata index over a single trusted native raw-store session.

No cached source text. Each witness is fetched by canonical ID from BDR and
checked by the existing TextNavigator witness contract. A changed raw stamp
invalidates the entire view; explicit reconstruction required. No concurrency,
external database mutation or general global-clock guarantee.
"""
from bisect import bisect_right
from dataclasses import asdict
from time import monotonic
from types import MappingProxyType
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.structural_text_recall import structural_text_symbol
from memoria_resolutiva.textual import tokenize
from .m1 import TextNavigator
from .navigator import NavigationLimit
from .property_witnesses import BoundPropertyInference,MAX_OBSERVATIONS

class StaleRawView(RuntimeError):pass

def stamp(raw):return raw.count,raw.last_sequence,raw.durable_sequence

class TemporalRawView:
    def __init__(self,raw):
        self.raw=raw
        self._stamp=stamp(raw)
        if self._stamp[0]>MAX_OBSERVATIONS:raise ValueError("raw snapshot cap")
        scopes={};ids=set()
        # Read every canonical raw envelope once; retain only trajectory metadata.
        # Build directly from authoritative raw, not a supplied derived index.
        for e in raw.ordered_from(0):
            oid=e["observation_id"];event=e["event"];scope=e["provenance"].get("hierarchy_id")
            if oid in ids:raise ValueError("duplicate raw observation")
            ids.add(oid)
            if not isinstance(scope,str) or not scope or scope.strip()!=scope:
                raise ValueError("invalid raw hierarchy")
            scopes.setdefault(scope,StructuralTrajectoryIndex()).ingest_addresses(
                event["trail"],hierarchy_id=scope,source_id=event["source_id"],
                sequence=event["sequence"],observation_id=oid)
        if len(ids)!=self._stamp[0]:raise ValueError("incomplete raw snapshot")
        self._scopes={}
        for scope,idx in scopes.items():
            rows={t.trajectory_id:t for t in idx.snapshot()}
            by_id={t.observation_id:t for t in rows.values()}
            postings={}
            for t in rows.values():
                for a in set(t.addresses):postings.setdefault(a,[]).append((t.sequence,t.trajectory_id))
            ordered={a:tuple(sorted(items)) for a,items in postings.items()}
            self._scopes[scope]=(MappingProxyType(rows),MappingProxyType(by_id),MappingProxyType(ordered),
                                 tuple(sorted(t.sequence for t in rows.values())))
        self.assert_fresh()
    def assert_fresh(self):
        if stamp(self.raw)!=self._stamp:raise StaleRawView("raw snapshot changed")
    def session(self,hierarchy,sequence,max_rows):
        self.assert_fresh()
        rows,by_id,postings,seqs=self._scopes.get(hierarchy,({}, {}, {}, ()))
        return TemporalAuditSession(self.raw,hierarchy,sequence,rows,postings,max_rows),VisibleIDs(by_id,sequence),bisect_right(seqs,sequence)

class VisibleIDs:
    def __init__(self,by_id,sequence):self._by_id=by_id;self._sequence=sequence
    def __contains__(self,oid):
        row=self._by_id.get(oid)
        return row is not None and row.sequence<=self._sequence
    def __getitem__(self,oid):
        if oid not in self:raise KeyError(oid)
        return self._by_id[oid].trajectory_id

class TemporalAuditSession:
    """Private host-only query session, not exposed as a general navigation API."""
    def __init__(self,raw,hierarchy,sequence,rows,postings,max_rows):
        self.raw=raw;self._hierarchy=hierarchy;self._sequence=sequence
        self._rows=rows;self._postings=postings;self._max_rows=max_rows
        self._calls=[];self._deadline=monotonic()+120
        self._evidence={}
    @property
    def audit(self):return tuple(self._calls)
    def _charge(self,name):
        if len(self._calls)>=256 or monotonic()>=self._deadline:raise NavigationLimit("session budget exhausted")
        self._calls.append(name)
    def _occurrence(self,tid):
        row=self._rows.get(tid)
        if row is None or row.sequence>self._sequence:raise ValueError("unknown or unauthorized occurrence")
        return row
    def refine_text(self,fragment):
        self._charge("refine_text")
        terms=tokenize(fragment)
        if len(terms)!=1:raise ValueError("one exact token required")
        address=structural_text_symbol(terms[0])
        postings=self._postings.get(address,())
        # Upper sentinel exceeds every actual ASCII trajectory ID. Apply
        # cutoff BEFORE candidate cap, without scanning future postings.
        n=bisect_right(postings,(self._sequence,"\U0010ffff"))
        if n>self._max_rows:return {"status":"bounded","matches":[]}
        if n==0:return {"status":"unresolved","matches":[]}
        selected=sorted((self._occurrence(tid) for _,tid in postings[:n]),key=lambda t:t.trajectory_id)
        subset=StructuralTrajectoryIndex.restore(selected)
        matches=subset.resolve_addresses([address],hierarchy_id=self._hierarchy,limit=self._max_rows+1)
        return {"status":"candidates","matches":[asdict(m) for m in matches]}
    def witnesses(self,trajectory_id):
        row=self._occurrence(trajectory_id)
        # Charge and validate through the existing canonical witness contract.
        # No source text is retained between witness reads or queries.
        try:
            envelope=self.raw.get(row.observation_id)
        except (KeyError,ValueError):
            self._charge("witnesses")
            return {"status":"unresolved","reason":"raw witness unavailable"}
        self._evidence={row.observation_id:envelope}
        try:return TextNavigator.witnesses(self,trajectory_id)
        finally:self._evidence={}

class CachedBoundPropertyInference(BoundPropertyInference):
    def __init__(self,identity_registry,property_registry,raw,view):
        super().__init__(identity_registry,property_registry,raw)
        if view.raw is not raw:raise ValueError("view belongs to another raw session")
        self.view=view
    def prepare(self,hierarchy,sequence,max_rows):
        return self.view.session(hierarchy,sequence,max_rows)
    def query(self,hierarchy,entity,prop,sequence,**limits):
        from .property_r8 import token
        token(entity);token(prop)
        if type(sequence) is not int or sequence<0:raise ValueError("invalid sequence")
        try:
            self.view.assert_fresh()
            out=super().query(hierarchy,entity,prop,sequence,**limits)
            self.view.assert_fresh()
            return out
        except StaleRawView:
            return {"status":"unresolved","reason":"stale_raw_view","value":None,"admitted":False,"truth_verified":False,
                    "query":{"hierarchy":hierarchy,"entity":entity,"property":prop,"sequence":sequence}}
