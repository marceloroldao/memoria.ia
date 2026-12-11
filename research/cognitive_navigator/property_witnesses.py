"""Research-only binding of admitted typed properties to canonical raw witnesses.

The host must supply a trusted common admission sequence (here event.sequence).
This is an exact controlled assertion grammar, not general language parsing.
A query never admits, changes or retracts observations.
"""
from time import monotonic
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize
from .evidence_path import RefinedNavigator
from .epistemic_guard import surface_kind
from .navigator import NavigationLimit
from .property_r8 import PropertyInference,token

MAX_OBSERVATIONS=20000

def matches_assertion(row,witness):
    text=witness.get("source_text")
    return (witness.get("status")=="observed" and witness.get("observation_id")==row["evidence_id"]
            and witness.get("source_id")==row["lineage"] and surface_kind(text)=="declarative_surface"
            and tokenize(text)==["o",row["property"],"de",row["entity"],"é",row["value"]])

class BoundPropertyInference:
    def __init__(self,identity_registry,property_registry,raw):
        self.core=PropertyInference(identity_registry,property_registry)
        self.properties=property_registry
        self.raw=raw

    def prepare(self,hierarchy,sequence,max_rows):
        # Build from authoritative raw prefix, not a possibly incomplete
        # derived index. The cutoff is applied before candidate caps.
        rows=tuple(e for e in self.raw.ordered_from(0)
                   if e["provenance"].get("hierarchy_id")==hierarchy and e["event"]["sequence"]<=sequence)
        idx=StructuralTrajectoryIndex()
        tids={}
        for e in rows:
            event=e["event"];oid=e["observation_id"]
            t=idx.ingest_addresses(event["trail"],hierarchy_id=hierarchy,source_id=event["source_id"],
                                   sequence=event["sequence"],observation_id=oid)
            if oid in tids:raise ValueError("duplicate raw observation")
            tids[oid]=t.trajectory_id
        nav=RefinedNavigator(idx,hierarchy_id=hierarchy,observations=rows,max_calls=256,max_rows=max_rows,max_seconds=120)
        return nav,tids,len(rows)

    def query(self,hierarchy,entity,prop,sequence,*,max_reads=64,max_rows=64):
        token(entity);token(prop)
        if type(sequence) is not int or sequence<0 or not 1<=max_reads<=128 or not 1<=max_rows<=128:
            raise ValueError("invalid audit coordinate or budget")
        start=monotonic();reads=0;verified={};operations=0
        base={"status":"unresolved","value":None,"admitted":False,"truth_verified":False,
              "query":{"hierarchy":hierarchy,"entity":entity,"property":prop,"sequence":sequence}}
        def stop(reason,**extra):
            return {**base,"reason":reason,"audit":{"reads":reads,"operations":operations,
                    "verified_ids":sorted(verified),**extra}}
        # Use the existing R6/R7/R8 resolver, but withhold its candidate until
        # actual witnesses and lexical entity coverage are independently checked.
        core=self.core.query(hierarchy,entity,prop,sequence)
        if "identity" not in core or core["identity"]["uncertain"]:
            return stop(core["reason"])
        rev,records=self.properties.select(hierarchy,sequence)
        if rev is None or rev.revision_id!=core["property_revision"]:
            return stop("property_revision_mismatch")
        labels={entity,*core["identity"]["aliases"]}
        by_id={r["evidence_id"]:r for r in records}
        relevant=[r for r in records if r["entity"] in labels]
        if self.raw.count>MAX_OBSERVATIONS:return stop("raw_snapshot_cap")
        nav,tids,visible_count=self.prepare(hierarchy,sequence,max_rows)
        preparation_ms=(monotonic()-start)*1000
        audit_start=monotonic()
        def check(oid):
            nonlocal reads,operations
            if oid in verified:return None
            row=by_id.get(oid)
            if row is None:return "unclassified_entity_occurrence"
            if oid not in tids:return "observation_unavailable_at_cutoff"
            if reads>=max_reads:return "audit_read_cap"
            w=nav.witnesses(tids[oid]);reads+=1;operations=len(nav.audit)
            if w.get("status")!="observed" or "source_text" not in w:return "raw_witness_unavailable"
            if w["sequence"]>rev.sequence:return "observation_after_admission"
            if not matches_assertion(row,w):return "typed_witness_mismatch"
            verified[oid]=w
            return None
        def reject(reason,oid=None):
            return stop(reason,observation_id=oid,visible_observations=visible_count,preparation_ms=preparation_ms,
                        audit_ms=(monotonic()-audit_start)*1000)
        try:
            for row in relevant:
                error=check(row["evidence_id"])
                if error:return reject(error,row["evidence_id"])
            for label in sorted(labels):
                located=nav.refine_text(label);operations=len(nav.audit)
                if located["status"]=="bounded":return reject("entity_coverage_cap")
                for hit in located["matches"]:
                    oid=nav._rows[hit["trajectory_id"]].observation_id
                    error=check(oid)
                    if error:return reject(error,oid)
                    if label not in tokenize(verified[oid]["source_text"]):return reject("entity_token_mismatch",oid)
        except NavigationLimit:return reject("navigation_budget")
        # An unclassified raw occurrence is never silently treated as irrelevant.
        eligible=set(core.get("eligible_evidence_ids",[]))
        if not eligible<=set(verified):return reject("incomplete_eligible_provenance")
        support=set(core.get("r8",{}).get("provenance_ids",[]))
        if not support<=eligible:return reject("r8_provenance_mismatch")
        return {**core,"raw_binding":{"scope":"exact_entity_tokens_at_host_admission_cutoff",
                    "visible_observations":visible_count,"reads":reads,"operations":operations,
                    "preparation_ms":preparation_ms,"audit_ms":(monotonic()-audit_start)*1000,
                    "verified_ids":sorted(verified),"witnesses":[verified[oid] for oid in sorted(eligible)],
                    "truth_verified":False}}
