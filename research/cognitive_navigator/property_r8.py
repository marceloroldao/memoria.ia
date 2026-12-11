"""Host-admitted typed property evidence, R6/R7/R8 research adapter.

No natural-language parsing or autonomous admission. The query names an exact
entity/property token and an explicit common admission-sequence cutoff.
"""
import json
from pathlib import Path
from memoria_resolutiva.evolving_address_state_v2 import PersistentEvolvingAddressStateJournalV2
from memoria_resolutiva.resolutive_inference_v2 import ResolutiveInferenceEngineV2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize
from .atomic_snapshots import AtomicSnapshotPersistence
from .identity_r6 import _address
from .identity_r7 import digest_words,words_digest
from .identity_retention import HistoryLimit,RetainedIdentityRegistry
from .m1 import canonical_json

FORMAT="mcn-admitted-properties-v1"
ADDRESS=_address("journal","property-registry-v1")
MAX_ROWS=128

def token(s):
    if not isinstance(s,str) or len(s.encode())>256 or tokenize(s)!=[s]:
        raise ValueError("invalid canonical property token")
    return s

def canonical(rows):
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise ValueError("property record cap")
    by={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"hierarchy","entity","property","value","lineage","evidence_id"}:
            raise ValueError("property record format")
        if any(not isinstance(v,str) or not v or v.strip()!=v or len(v.encode())>256 for v in row.values()):
            raise ValueError("invalid property field")
        for k in ("entity","property","value"):token(row[k])
        key=(row["hierarchy"],row["evidence_id"])
        if key in by and by[key]!=row:raise ValueError("conflicting evidence id")
        by[key]=dict(row)
    return [by[k] for k in sorted(by)]

class PropertyRegistry:
    def __init__(self,root):
        root=Path(root)
        self.persistence=AtomicSnapshotPersistence(root/"payload",namespace=FORMAT)
        self.journal=PersistentEvolvingAddressStateJournalV2(root/"journal",backend="bdr",allow_fallback=False)
    def publish(self,hierarchy,sequence,rows):
        if not isinstance(hierarchy,str) or not hierarchy or hierarchy.strip()!=hierarchy or type(sequence) is not int or sequence<0:
            raise ValueError("invalid admission coordinate")
        rows=canonical(rows)
        if any(r["hierarchy"]!=hierarchy for r in rows):raise ValueError("foreign property record")
        history=self.journal.history(ADDRESS,hierarchy_id=hierarchy)
        if history and sequence<history[-1].sequence:raise ValueError("backward revision")
        receipt=self.persistence.store_bytes(canonical_json({"format":FORMAT,"rows":rows}).encode())
        return self.journal.append(ADDRESS,hierarchy_id=hierarchy,sequence=sequence,
            payload_addresses=digest_words(receipt.sha256),provenance_ids=sorted(r["evidence_id"] for r in rows))
    def select(self,hierarchy,sequence):
        if type(sequence) is not int or sequence<0:raise ValueError("invalid sequence")
        history=self.journal.history(ADDRESS,hierarchy_id=hierarchy)
        rev=next((r for r in reversed(history) if r.sequence<=sequence),None)
        if rev is None:return None,None
        # Actual R8 temporal inference: history operation returns the admitted
        # revision set; independently verify the chosen revision is in it.
        temporal=ResolutiveInferenceEngineV2(StructuralTrajectoryIndex(),state_reader=self.journal).infer_temporal_state(
            ADDRESS,hierarchy_id=hierarchy,operation="history")
        if temporal.status!="resolved" or rev not in temporal.temporal.revisions:raise ValueError("R8 temporal history mismatch")
        digest=words_digest(rev.payload_addresses)
        raw=self.persistence.load_bytes({"backend":"bdr","state_id":FORMAT+":"+digest,"sha256":digest})
        obj=json.loads(raw)
        if set(obj)!={"format","rows"} or obj["format"]!=FORMAT:raise ValueError("property snapshot format")
        rows=canonical(obj["rows"])
        if canonical_json({"format":FORMAT,"rows":rows}).encode()!=raw or any(r["hierarchy"]!=hierarchy for r in rows) or tuple(sorted(r["evidence_id"] for r in rows))!=rev.provenance_ids:
            raise ValueError("property snapshot mismatch")
        return rev,rows

class PropertyInference:
    def __init__(self,identity_registry,property_registry):
        self.identity=RetainedIdentityRegistry(identity_registry)
        self.properties=property_registry
    def query(self,hierarchy,entity,prop,sequence):
        token(entity);token(prop)
        if type(sequence) is not int or sequence<0:raise ValueError("invalid sequence")
        result={"status":"unresolved","reason":"revision_unavailable","value":None,"admitted":False,
                "truth_verified":False,"query":{"hierarchy":hierarchy,"entity":entity,"property":prop,"sequence":sequence}}
        try:irev,view=self.identity.select(hierarchy,sequence=sequence)
        except HistoryLimit:return {**result,"reason":"identity_history_cap"}
        prev,rows=self.properties.select(hierarchy,sequence)
        if irev is None or prev is None:return result
        identity=view.resolve(entity)
        result.update(identity_revision=irev.revision_id,identity_sequence=irev.sequence,
            property_revision=prev.revision_id,property_sequence=prev.sequence,identity=identity)
        if identity["uncertain"]:return {**result,"reason":"identity_uncertain"}
        labels={entity,*identity["aliases"]}
        selected=[r for r in rows if r["entity"] in labels and r["property"]==prop]
        result["eligible_evidence_ids"]=[r["evidence_id"] for r in selected]
        if not selected:return {**result,"reason":"no_property_evidence"}
        # Only independently admitted same-property observations are eligible.
        # Normalize directly supported aliases to the query key, keeping each
        # original occurrence/provenance distinct; never stitch trajectories.
        subject=_address("property-entity",entity);attribute=_address("property-name",prop)
        values={};idx=StructuralTrajectoryIndex()
        for seq,row in enumerate(selected):
            a=_address("property-value",row["value"])
            if a in (subject,attribute) or subject==attribute or (a in values and values[a]!=row["value"]):
                raise ValueError("property address collision")
            values[a]=row["value"]
            idx.ingest_addresses([subject,attribute,a],hierarchy_id=hierarchy,
                source_id=row["lineage"],sequence=seq,observation_id=row["evidence_id"])
        before=idx.snapshot()
        core=ResolutiveInferenceEngineV2(idx).infer_structural([subject,attribute],hierarchy_id=hierarchy)
        assert idx.snapshot()==before
        result["r8"]={"status":core.status,"source_tier":core.source_tier,
            "value":values.get(core.resolved_address),"competing_values":[values[a] for a in core.competing_addresses if a in values],
            "provenance_ids":list(core.provenance_ids),"trajectory_ids":list(core.supporting_trajectory_ids),
            "conflicts":list(core.conflicts),"bounded":core.bounded_out,"llm_calls":core.diagnostics.llm_calls}
        # R8 ranks attractors, not truth. Do not permit majority to erase
        # a distinct admitted competing value in this experimental policy.
        result["observed_values"]=sorted(values.values())
        if len(values)>1:return {**result,"status":"conflict","reason":"competing_admitted_values"}
        if core.status!="resolved" or core.bounded_out or core.conflicts or core.resolved_address not in values:
            return {**result,"reason":"r8_not_unambiguous"}
        if not core.provenance_ids or not set(core.provenance_ids)<=set(result["eligible_evidence_ids"]):
            return {**result,"reason":"r8_provenance_mismatch"}
        return {**result,"status":"hypothesis","reason":"typed_r8_supported_not_truth","value":values[core.resolved_address]}
