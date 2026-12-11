"""Research-only identity snapshots selected by the actual native R7 journal.

R7 records admission order, not wall-clock validity or truth. Registry updates
are complete host-approved snapshots. No automatic admissions or retractions.
"""
from pathlib import Path
from memoria_resolutiva.evolving_address_state_v2 import PersistentEvolvingAddressStateJournalV2
from .atomic_snapshots import AtomicSnapshotPersistence
from .identity_r6 import IdentityView,canonical_records,save_registry,load_registry,_address

NAMESPACE="mcn-r7-identity-registry-v1"
ADDRESS=_address("journal","identity-registry-v1")

class ConservativeIdentityView(IdentityView):
    """Preserve same-lineage hints that R6 correctly excludes from support."""
    def __init__(self,records,hierarchy_id):
        rows=canonical_records(records)
        super().__init__(rows,hierarchy_id)
        self._groups={}
        for row in rows:
            if row["hierarchy"]==hierarchy_id:
                key=(row["context"],row["terminal"])
                self._groups.setdefault(key,{}).setdefault(row["label"],set()).add(row["evidence_id"])
    def resolve(self,label):
        out=super().resolve(label)
        known=set(out["aliases"])|set(out["uncertain"])|{label}
        hints={}
        for group in self._groups.values():
            if label in group:
                for other,ids in group.items():
                    if other not in known:
                        hints.setdefault(other,set()).update(ids|group[label])
        out["uncertain"]=sorted(set(out["uncertain"])|set(hints))
        out["insufficient_hints"]=[{"alias":a,"evidence_ids":sorted(hints[a]),"state":"not_admitted_as_equivalent"} for a in sorted(hints)]
        return out

def digest_words(digest):
    if len(digest)!=64:raise ValueError("invalid registry digest")
    return tuple(int(digest[i:i+16],16) for i in range(0,64,16))

def words_digest(words):
    if len(words)!=4 or any(type(w) is not int or not 0<=w<2**64 for w in words):
        raise ValueError("invalid registry pointer")
    return "".join(f"{w:016x}" for w in words)

class TemporalIdentityRegistry:
    """Single trusted writer; content-addressed registry before R7 publication."""
    def __init__(self,root):
        self.root=Path(root)
        self.persistence=AtomicSnapshotPersistence(self.root/"registry",namespace=NAMESPACE)
        self.journal=PersistentEvolvingAddressStateJournalV2(self.root/"journal",backend="bdr",allow_fallback=False)
    def publish(self,hierarchy_id,sequence,records):
        if not isinstance(hierarchy_id,str) or not hierarchy_id or hierarchy_id.strip()!=hierarchy_id:
            raise ValueError("invalid hierarchy")
        if type(sequence) is not int or sequence<0:raise ValueError("invalid sequence")
        rows=canonical_records(records)
        if any(r["hierarchy"]!=hierarchy_id for r in rows):raise ValueError("foreign registry record")
        # Validate before publishing a revision; no partial registry view.
        ConservativeIdentityView(rows,hierarchy_id)
        history=self.journal.history(ADDRESS,hierarchy_id=hierarchy_id)
        if history and sequence<history[-1].sequence:raise ValueError("sequence cannot move backward")
        receipt=save_registry(self.persistence,rows)
        return self.journal.append(ADDRESS,hierarchy_id=hierarchy_id,sequence=sequence,
            payload_addresses=digest_words(receipt.sha256),provenance_ids=sorted(r["evidence_id"] for r in rows))
    def history(self,hierarchy_id):
        return self.journal.history(ADDRESS,hierarchy_id=hierarchy_id)
    def select(self,hierarchy_id,*,sequence=None,revision_id=None):
        if sequence is not None and revision_id is not None:raise ValueError("one temporal selector")
        if sequence is not None and (type(sequence) is not int or sequence<0):raise ValueError("invalid sequence")
        history=self.history(hierarchy_id)
        if revision_id is not None:
            selected=next((r for r in history if r.revision_id==revision_id),None)
        elif sequence is not None:
            selected=next((r for r in reversed(history) if r.sequence<=sequence),None)
        else:
            selected=self.journal.current_revision(ADDRESS,hierarchy_id=hierarchy_id)
        if selected is None:return None,None
        digest=words_digest(selected.payload_addresses)
        rows=load_registry(self.persistence,{"backend":"bdr","state_id":NAMESPACE+":"+digest,"sha256":digest})
        if any(r["hierarchy"]!=hierarchy_id for r in rows) or tuple(sorted(r["evidence_id"] for r in rows))!=selected.provenance_ids:
            raise ValueError("registry revision provenance mismatch")
        return selected,ConservativeIdentityView(rows,hierarchy_id)

class TemporalIdentityShadow:
    """Historical identity context only; the caller supplies the text snapshot.

    Never silently substitutes the current revision for an unknown anchor.
    """
    def __init__(self,schema,registry):
        self.schema=schema;self.registry=registry
    def propose(self,question,nav,*,hierarchy_id,sequence=None,revision_id=None,**limits):
        from .epistemic_guard import EpistemicShadow
        if nav._hierarchy!=hierarchy_id:
            return {"status":"unresolved","reason":"identity_scope_mismatch","candidate":None,"operations":0,"admitted":False}
        revision,view=self.registry.select(hierarchy_id,sequence=sequence,revision_id=revision_id)
        if revision is None:
            return {"status":"unresolved","reason":"identity_revision_unavailable","candidate":None,"operations":0,"admitted":False}
        out=EpistemicShadow(self.schema,identity_view=view).propose(question,nav,**limits)
        return {**out,"identity_revision":{"id":revision.revision_id,"sequence":revision.sequence,
            "predecessor":revision.predecessor_revision_id,"hierarchy":revision.hierarchy_id,
            "registry_sha256":words_digest(revision.payload_addresses),"provenance_ids":list(revision.provenance_ids),
            "temporal_scope":"identity_registry_only","truth_verified":False}}
