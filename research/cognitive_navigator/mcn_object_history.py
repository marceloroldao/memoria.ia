"""Research adapter. One trusted writer, admitted object IDs and property events only."""
import json
from pathlib import Path


def checked(value):
    if not isinstance(value,str) or not value or value!=value.strip() or len(value.encode())>256:
        raise ValueError("invalid field")
    return value


def clock(value):
    if type(value) is not int or value<0:
        raise ValueError("invalid admission sequence")
    return value


def resolve_object(rows,view,label):
    """A primary ID or a unique direct R7 alias, never a similarity match."""
    checked(label)
    targets = {r["terminal"] for r in rows if r["label"]==label}
    if len(targets)!=1:
        return None
    target = next(iter(targets))
    if {r["terminal"] for r in rows if r["label"]==target}!={target}:
        return None
    if target==label:
        return target
    proof = view.resolve(label)
    if target in proof["aliases"] and not proof["uncertain"]:
        return target
    return None


def summarize(events):
    # Input is one verified stream in admission order. Repeated observations
    # of the same value are retained but do not count as a change.
    changes = []
    for event in events:
        if not changes or event["value"]!=changes[-1]["value"]:
            changes.append(event)
    return dict(current=events[-1] if events else None,
                previous=changes[-2] if len(changes)>1 else None,
                changes=len(changes)-1 if changes else 0,history=events)


NAMESPACE = "mcn-object-properties-v1"


class ObjectHistory:
    def __init__(self,root):
        from .identity_r7 import TemporalIdentityRegistry
        from .atomic_snapshots import AtomicSnapshotPersistence
        from memoria_resolutiva.evolving_address_state_v2 import PersistentEvolvingAddressStateJournalV2
        root = Path(root)
        self.registry = TemporalIdentityRegistry(root/"identity")
        self.storage = AtomicSnapshotPersistence(root/"properties",namespace=NAMESPACE)
        self.journal = PersistentEvolvingAddressStateJournalV2(root/"events",backend="bdr",allow_fallback=False)

    def identity(self,scope,label,at):
        from .identity_r6 import load_registry
        from .identity_r7 import NAMESPACE as registry_ns,words_digest
        rev,view = self.registry.select(checked(scope),sequence=clock(at))
        if rev is None:
            return None
        digest = words_digest(rev.payload_addresses)
        rows = load_registry(self.registry.persistence,dict(backend="bdr",
            state_id=registry_ns+":"+digest,sha256=digest))
        return resolve_object(rows,view,label)

    @staticmethod
    def address(uid,prop):
        from .identity_r6 import _address
        return _address(NAMESPACE,json.dumps([checked(uid),checked(prop)],ensure_ascii=True))

    def events(self,scope,uid,prop,at):
        from .identity_r7 import words_digest
        history = self.journal.history(self.address(uid,prop),hierarchy_id=scope)
        result = []
        for rev in history:
            if rev.sequence>at:
                continue
            digest = words_digest(rev.payload_addresses)
            raw = self.storage.load_bytes(dict(backend="bdr",state_id=NAMESPACE+":"+digest,sha256=digest))
            event = json.loads(raw)
            if (event["scope"],event["object"],event["property"],event["sequence"],(event["source"],))!=(
                    scope,uid,prop,rev.sequence,rev.provenance_ids):
                raise ValueError("event provenance mismatch")
            result.append(event)
        return result

    def admit(self,scope,uid,prop,value,sequence,source):
        from .identity_r7 import digest_words
        # Only the registered canonical ID can be used to write.
        if self.identity(scope,checked(uid),sequence)!=uid:
            raise ValueError("unregistered primary ID")
        event = dict(scope=scope,object=uid,property=checked(prop),value=checked(value),
                     sequence=clock(sequence),source=checked(source))
        stream = self.events(scope,uid,prop,float("inf"))
        for old in stream:
            if old==event:
                return False
            if old["source"]==source or old["sequence"]>=sequence:
                raise ValueError("conflicting or out-of-order event")
        receipt = self.storage.store_bytes(json.dumps(event,sort_keys=True).encode())
        self.journal.append(self.address(uid,prop),hierarchy_id=scope,sequence=sequence,
            payload_addresses=digest_words(receipt.sha256),provenance_ids=[source])
        return True

    def read(self,scope,label,prop,at):
        uid = self.identity(scope,label,at)
        if uid is None:
            return dict(status="unresolved")
        events = self.events(scope,uid,prop,at)
        return dict(status="observed" if events else "unknown_property",object=uid,**summarize(events))
