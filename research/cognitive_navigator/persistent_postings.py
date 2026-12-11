"""Experimental content-addressed posting snapshot; host-only create/reopen."""
import hashlib
import json
import os
from pathlib import Path
from types import MappingProxyType
from tempfile import NamedTemporaryFile
from memoria_resolutiva.structural_state_persistence import ContentAddressedStatePersistence
from .indexed_locator import AddressPostings
from .m1 import TextNavigator, canonical_json

FORMAT="mcn-address-postings-v1"
NAMESPACE="mcn-address-postings-v1"

def scope_rows(index,hierarchy_id):
    if not isinstance(hierarchy_id,str) or not hierarchy_id or hierarchy_id.strip()!=hierarchy_id:
        raise ValueError("trusted hierarchy required")
    return {r.trajectory_id:r for r in index.snapshot() if r.hierarchy_id==hierarchy_id}

def fingerprint(rows,hierarchy_id):
    # Canonical identity includes the ordered addresses and occurrence provenance.
    data=[(tid,r.source_id,r.sequence,r.observation_id,r.addresses) for tid,r in sorted(rows.items())]
    return hashlib.sha256(canonical_json([hierarchy_id,data]).encode("utf-8")).hexdigest()

def payload_for(postings):
    # Store ordinal references rather than repeating long occurrence IDs.
    tids=sorted(postings.rows)
    ordinal={tid:i for i,tid in enumerate(tids)}
    return canonical_json({"format":FORMAT,"hierarchy_id":postings.hierarchy_id,
        "source_sha256":fingerprint(postings.rows,postings.hierarchy_id),
        "rows":len(tids),"postings":[[str(a),sorted(ordinal[t] for t in ids)]
                         for a,ids in sorted(postings.postings.items())]}).encode("utf-8")

class PersistentPostings:
    """Not exposed as a model tool. Single trusted writer; read rejects stale snapshots."""
    def __init__(self,root,*,backend="bdr"):
        if backend not in ("sqlite","bdr"):
            raise ValueError("explicit backend required")
        self.root=Path(root)
        self.backend=backend
        self.pointer=self.root/"current.json"
        self.persistence=ContentAddressedStatePersistence(self.root/"payload",
            namespace=NAMESPACE,backend=backend,allow_fallback=False)

    def build(self,index,hierarchy_id):
        rows=scope_rows(index,hierarchy_id)
        postings=AddressPostings(rows.values(),hierarchy_id)
        payload=payload_for(postings)
        receipt=self.persistence.store_bytes(payload)
        if receipt.backend!=self.backend:
            raise ValueError("wrong persistence backend")
        manifest={"format":FORMAT,"receipt":receipt.as_dict(),"hierarchy_id":hierarchy_id,
                  "source_sha256":fingerprint(rows,hierarchy_id)}
        self.root.mkdir(parents=True,exist_ok=True)
        tmp=None
        try:
            with NamedTemporaryFile(dir=self.root,delete=False,mode="w",encoding="utf-8") as f:
                tmp=Path(f.name)
                f.write(canonical_json(manifest)+"\n");f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.pointer)
            # Persist directory entry on POSIX.
            fd=os.open(self.root,os.O_RDONLY)
            try: os.fsync(fd)
            finally: os.close(fd)
        finally:
            if tmp is not None and tmp.exists(): tmp.unlink()
        return postings,len(payload)

    def reopen(self,index,hierarchy_id):
        rows=scope_rows(index,hierarchy_id)
        digest=fingerprint(rows,hierarchy_id)
        manifest=json.loads(self.pointer.read_text("utf-8"))
        if (manifest.get("format")!=FORMAT or manifest.get("hierarchy_id")!=hierarchy_id
                or manifest.get("source_sha256")!=digest):
            raise ValueError("stale or unauthorized posting snapshot")
        receipt=manifest["receipt"]
        if receipt.get("backend")!=self.backend or receipt.get("state_id")!=NAMESPACE+":"+receipt.get("sha256",""):
            raise ValueError("invalid posting receipt")
        data=json.loads(self.persistence.load_bytes(receipt))
        if (data.get("format")!=FORMAT or data.get("hierarchy_id")!=hierarchy_id
                or data.get("source_sha256")!=digest or data.get("rows")!=len(rows)):
            raise ValueError("posting snapshot mismatch")
        tids=sorted(rows)
        decoded={}
        # Validate every membership, including completeness. This is still O(N).
        expected=sum(len(set(r.addresses)) for r in rows.values())
        total=0
        for address,ordinals in data["postings"]:
            a=int(address)
            if str(a)!=address or a<0 or a in decoded or not ordinals:
                raise ValueError("noncanonical posting address")
            if any(type(i) is not int or i<0 or i>=len(tids) for i in ordinals) or ordinals!=sorted(set(ordinals)):
                raise ValueError("invalid occurrence ordinal")
            ids=tuple(tids[i] for i in ordinals)
            if any(a not in rows[tid].addresses for tid in ids):
                raise ValueError("posting outside occurrence")
            decoded[a]=ids
            total+=len(ids)
        if total!=expected:
            raise ValueError("incomplete postings")
        out=AddressPostings.__new__(AddressPostings)
        out.hierarchy_id=hierarchy_id
        out.rows=MappingProxyType(rows)
        out.postings=MappingProxyType(decoded)
        return out

class ReopenedTextNavigator(TextNavigator):
    def __init__(self,index,*,hierarchy_id,postings,**kwargs):
        super().__init__(index,hierarchy_id=hierarchy_id,**kwargs)
        if postings.hierarchy_id!=hierarchy_id or fingerprint(self._rows,hierarchy_id)!=fingerprint(postings.rows,hierarchy_id):
            raise ValueError("posting snapshot mismatch")
        self._postings=postings

    def locate(self,addresses):
        self._charge("locate")
        return self._postings.locate(self._addresses(addresses),max_rows=self._max_rows)
