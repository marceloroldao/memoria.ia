"""Experimental authenticated skill admission, single trusted host writer.

A signed receipt attests to a bounded, independently scored validation run.
One native BDR batch publishes the immutable generation and active pointer.
No LLM has access to this interface or the host key. No general truth,
external rollback protection or concurrent-writer CAS claim.
"""
import hmac
import json
import uuid
from pathlib import Path
from .anchored_temporal_view import sign
from .atomic_snapshots import AtomicSnapshotPersistence,MARKER,pack,unpack
from .induced_goal_procedures import propose,encode,digest,InducedRouter
from .online_goal_acquisition import propose_one
from .live_goal_protocol_ablation import score
from .temporal_raw_view import stamp

FORMAT="mcn-skill-admission-v1"
HEAD="mcn:skills:active"

def signed(key,body):return {"body":body,"hmac":sign(key,body)}
def verify(key,obj):
    if not isinstance(obj,dict) or set(obj)!={"body","hmac"} or not isinstance(obj["hmac"],str) or not hmac.compare_digest(sign(key,obj["body"]),obj["hmac"]):
        raise ValueError("untrusted admission receipt")
    return obj["body"]

def source_data(sources):
    return [[a.decode("utf-8"),arm,cutoff] for a,arm,cutoff in sources]
def source_tuples(data):
    return [(a.encode("utf-8"),arm,cutoff) for a,arm,cutoff in data]
def hash_obj(obj):return digest(encode(obj))

def validation_state(t):
    # Real native raw state and typed registry indexes. These are captured
    # during validation, not a promise that a later live corpus is unchanged.
    t.resolver.view.assert_fresh()
    raw=t.resolver.raw
    return {"scope":t.hierarchy,"cutoff":t.cutoff,"stamp":list(stamp(raw)),
            "commitment":raw.commitment.hex(),"identity_index":digest(t.identity.journal.index_path.read_bytes()),
            "property_index":digest(t.properties.journal.index_path.read_bytes())}

class SkillAdmission:
    def __init__(self,root,key):
        sign(key,{})
        self._key=key
        self._store=AtomicSnapshotPersistence(Path(root),namespace=FORMAT)

    def _write(self,db,marker,state):
        payload=encode(state);sha=digest(payload);key=FORMAT+":"+sha
        pointer=signed(self._key,{"format":FORMAT,"store":state["store"],"generation":state["generation"],"sha":sha})
        existing=db.get(key)
        if existing is not None and unpack(existing)!=payload:raise ValueError("state collision")
        entries=[(key,pack(payload)),(HEAD,encode(pointer))]
        if marker is None:entries.append((MARKER,self._store.marker))
        seq=db.put_many(entries,True)
        if db.durable_sequence<seq:raise RuntimeError("admission durability not confirmed")
        return {"sha":sha,"generation":state["generation"],"native_sequence":seq,"programs":len(state["library"]["programs"])}

    def _read(self,db):
        raw=db.get(HEAD)
        if raw is None:raise ValueError("uninitialized skill store")
        pointer=json.loads(raw);body=verify(self._key,pointer)
        if encode(pointer)!=raw or body.get("format")!=FORMAT:raise ValueError("invalid active pointer")
        sha=body["sha"];frame=db.get(FORMAT+":"+sha)
        if frame is None:raise ValueError("missing active generation")
        data=unpack(frame)
        if digest(data)!=sha:raise ValueError("generation digest")
        state=json.loads(data)
        if encode(state)!=data or state["store"]!=body["store"] or state["generation"]!=body["generation"]:raise ValueError("generation identity")
        if encode(propose(source_tuples(state["sources"])))!=encode(state["library"]):raise ValueError("library provenance")
        if state["generation"]:
            receipt=verify(self._key,state["receipt"])
            if receipt["store"]!=state["store"] or receipt["parent"]!=state["parent"] or receipt["candidate"]!=hash_obj({"sources":state["sources"],"library":state["library"]}) or receipt["validation"]!=hash_obj(state["validation"]) or receipt["generation"]!=state["generation"]:
                raise ValueError("admission binding")
        return state,sha

    def initialize(self,sources,*,host_approved=False):
        if host_approved is not True:raise ValueError("host approval required")
        db,marker=self._store._open()
        try:
            if marker is not None:raise ValueError("already initialized")
            lib=propose(sources)
            InducedRouter(lib,sources,host_approved=True)
            return self._write(db,marker,{"store":uuid.uuid4().hex,"generation":0,"parent":None,
                "sources":source_data(sources),"library":lib,"receipt":None,"validation":[]})
        finally:db.close()

    def active(self):
        db,_=self._store._open()
        try:
            state,sha=self._read(db)
            return state,sha,db.last_sequence
        finally:db.close()

    def router(self):
        state,_,_=self.active()
        return InducedRouter(state["library"],source_tuples(state["sources"]),host_approved=True)

    def _candidate(self,state,entry,cutoff):
        candidate,reason=propose_one(source_tuples(state["sources"]),entry,cutoff,host_approved=True)
        if candidate is None:raise ValueError(reason)
        src,lib,_=candidate
        old={p["name"] for p in state["library"]["programs"]}
        new=[p["name"] for p in lib["programs"] if p["name"] not in old]
        if len(new)!=1:raise ValueError("not a single addition")
        return {"sources":source_data(src),"library":lib},new[0]

    def issue(self,entry,cutoff,checks,*,host_approved=False):
        if host_approved is not True:raise ValueError("host approval required")
        state,parent,_=self.active()
        child,skill=self._candidate(state,entry,cutoff)
        router=InducedRouter(child["library"],source_tuples(child["sources"]),host_approved=True)
        checks=list(checks)
        if not 2<=len(checks)<=64:raise ValueError("validation bounds")
        definitions=[c for c,_ in checks]
        ids=[hash_obj(c) for c in definitions]
        if len(set(ids))!=len(ids):raise ValueError("duplicate validation")
        if not {hash_obj(c["case"]) for c in state["validation"]}<=set(ids):raise ValueError("prior validation missing")
        source_case=entry["case"]
        source_entities={g["args"]["entity"] for g in source_case["goals"]}
        results=[];positive=False;negative=False
        for c,make_tools in checks:
            if c["question"]==source_case["question"] or source_entities & {g["args"]["entity"] for g in c["goals"]}:
                raise ValueError("source overlaps validation")
            t=make_tools();before=validation_state(t)
            out=router.run(c["question"],t);after=validation_state(t)
            ok=before==after and (score(out["packets"],c["goals"]) if c["goals"] else not out["packets"])
            results.append({"case":c,"state":before,"result":out,"passed":ok})
            if c["goals"] and ok and out.get("skill")==skill:positive=True
            if not c["goals"] and ok and hash_obj(c) not in {hash_obj(v["case"]) for v in state["validation"]}:negative=True
        if not (positive and negative and all(v["passed"] for v in results)):
            return None,results
        body={"format":FORMAT,"store":state["store"],"generation":state["generation"]+1,"parent":parent,
              "candidate":hash_obj(child),"source":hash_obj({"entry":entry,"cutoff":cutoff}),
              "skill":skill,"validation":hash_obj(results)}
        return signed(self._key,body),results

    def admit(self,entry,cutoff,receipt,validation,*,host_approved=False,hook=None):
        if host_approved is not True:raise ValueError("host approval required")
        body=verify(self._key,receipt)
        db,marker=self._store._open()
        try:
            state,parent=self._read(db)
            if body.get("store")!=state["store"]:raise ValueError("foreign admission receipt")
            if body.get("parent")!=parent or body.get("generation")!=state["generation"]+1:raise ValueError("stale admission receipt")
            child,skill=self._candidate(state,entry,cutoff)
            expected={"format":FORMAT,"store":state["store"],"generation":state["generation"]+1,"parent":parent,
                      "candidate":hash_obj(child),"source":hash_obj({"entry":entry,"cutoff":cutoff}),
                      "skill":skill,"validation":hash_obj(validation)}
            if body!=expected:raise ValueError("admission receipt mismatch")
            if not validation or not all(v["passed"] is True for v in validation):raise ValueError("validation failed")
            new={"store":state["store"],"generation":body["generation"],"parent":parent,**child,"receipt":receipt,"validation":validation}
            if hook:hook("before_batch")
            published=self._write(db,marker,new)
            if hook:hook("after_batch")
            return published
        finally:db.close()
