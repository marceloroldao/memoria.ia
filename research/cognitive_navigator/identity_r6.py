"""Research host adapter for the existing R6 convergence engine.

Typed, independently admitted registry observations only. A shared attribute
in ordinary conversation is NOT identity evidence. Registry context, lineage
and terminal identity keys are supplied by trusted host; no automatic admission.
"""
import json
import hashlib
from dataclasses import asdict
from memoria_resolutiva.structural_text_recall import structural_text_symbol
from memoria_resolutiva.structural_equivalence_v2 import StructuralEquivalenceEngineV2,structural_signature_v2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize
from .m1 import canonical_json

FORMAT="mcn-admitted-identity-registry-v1"
MAX_RECORDS=64
def _address(kind,value):
    return int.from_bytes(hashlib.blake2b(("mcn-identity:"+kind+"\0"+value).encode(),digest_size=8).digest(),"big")

def canonical_records(records):
    if not isinstance(records,list) or len(records)>MAX_RECORDS:raise ValueError("identity record cap")
    rows={}
    for row in records:
        if not isinstance(row,dict) or set(row)!={"hierarchy","lineage","context","label","terminal","evidence_id"}:
            raise ValueError("identity record format")
        if any(not isinstance(v,str) or not v or v.strip()!=v or len(v.encode())>256 for v in row.values()):
            raise ValueError("invalid identity field")
        if tokenize(row["label"])!=[row["label"]]:raise ValueError("identity label must be canonical token")
        key=(row["hierarchy"],row["evidence_id"])
        if key in rows and rows[key]!=row:raise ValueError("conflicting admitted evidence")
        rows[key]=dict(row)
    return [rows[k] for k in sorted(rows)]

def save_registry(persistence,records):
    return persistence.store_bytes(canonical_json({"format":FORMAT,"records":canonical_records(records)}).encode())

def load_registry(persistence,receipt):
    raw=persistence.load_bytes(receipt);obj=json.loads(raw)
    if set(obj)!={"format","records"} or obj["format"]!=FORMAT:raise ValueError("identity registry format")
    rows=canonical_records(obj["records"])
    if canonical_json({"format":FORMAT,"records":rows}).encode()!=raw:raise ValueError("noncanonical registry")
    return rows

class IdentityView:
    def __init__(self,records,hierarchy_id):
        self.hierarchy_id=hierarchy_id
        index=StructuralTrajectoryIndex()
        labels={};origins={};buckets={};addresses={}
        def checked(addr,identity):
            if addr in addresses and addresses[addr]!=identity:raise ValueError("address collision")
            addresses[addr]=identity;return addr
        for seq,row in enumerate(canonical_records(records)):
            if row["hierarchy"]!=hierarchy_id:continue
            label=row["label"];ctx=row["context"];terminal=row["terminal"]
            a=checked(structural_text_symbol(label),("label",label))
            bridge=(checked(_address("context",ctx),("context",ctx)),checked(_address("type","registry-identity"),("type","registry-identity")))
            end=checked(_address("terminal",terminal),("terminal",terminal))
            group=buckets.setdefault(ctx,{})
            group[label]=group.get(label,0)+1
            # R6 truncates large buckets. Keep every pair below native caps:
            # <= 8 occurrences per label => <=64 cross-product witnesses.
            if group[label]>8 or len(group)>16:raise ValueError("identity bucket cap")
            t=index.ingest_addresses([a,*bridge,end],hierarchy_id=hierarchy_id,source_id=row["lineage"],
                sequence=seq,observation_id=row["evidence_id"])
            labels[structural_signature_v2((a,),hierarchy_id=hierarchy_id)]=label
            origins[t.trajectory_id]=row["evidence_id"]
        self.snapshot=StructuralEquivalenceEngineV2(index).snapshot(hierarchy_id=hierarchy_id)
        if self.snapshot.skipped_hyperdense_bridges:raise ValueError("identity coverage unavailable")
        self._labels=labels;self._origins=origins
        self._witnesses={w.witness_id:w for w in self.snapshot.witnesses}
    def resolve(self,label):
        sig=structural_signature_v2((structural_text_symbol(label),),hierarchy_id=self.hierarchy_id)
        aliases=[];uncertain=[];proof=[]
        for c in self.snapshot.candidates:
            if sig not in (c.left_signature_id,c.right_signature_id):continue
            other=c.right_signature_id if sig==c.left_signature_id else c.left_signature_id
            name=self._labels[other]
            # Stronger than core R6 majority: no observed divergence tolerated.
            supported=c.state=="supported" and c.independent_divergence==0
            if supported:aliases.append(name)
            else:uncertain.append(name)
            ids=c.supporting_witness_ids+c.contradicting_witness_ids
            observations=sorted({self._origins[t] for wid in ids for t in (
                self._witnesses[wid].left_trajectory_id,self._witnesses[wid].right_trajectory_id)})
            proof.append({"alias":name,"r6_state":c.state,"usable":supported,
                "support_pairs":c.independent_convergence,"divergent_pairs":c.independent_divergence,
                "witness_ids":list(ids),"admitted_evidence_ids":observations})
        return {"label":label,"aliases":sorted(aliases),"uncertain":sorted(uncertain),"proof":sorted(proof,key=lambda p:p["alias"])}
