"""Opt-in R7 prefix audit. Withdrawal is not evidence of nonidentity.

Only direct historical indications in the selected hierarchy are retained.
No future revisions, transitive closure, or automatic admission. A fresh
host-admitted supported pair may restore usability; current divergence wins.
"""
MAX_HISTORY=32

class HistoricalIdentityView:
    def __init__(self,current,earlier):
        self.hierarchy_id=current.hierarchy_id
        self.current=current
        self.earlier=tuple(earlier)
        if any(v.hierarchy_id!=self.hierarchy_id for _,v in self.earlier):
            raise ValueError("foreign history")
    def resolve(self,label):
        out=self.current.resolve(label)
        current=set(out["aliases"])|set(out["uncertain"])
        retired={}
        for rev,view in self.earlier:
            prior=view.resolve(label)
            for alias in set(prior["aliases"])|set(prior["uncertain"]):
                if alias in current:continue
                evidence=set()
                for p in prior["proof"]:
                    if p["alias"]==alias:evidence.update(p["admitted_evidence_ids"])
                for p in prior["insufficient_hints"]:
                    if p["alias"]==alias:evidence.update(p["evidence_ids"])
                retired[alias]={"alias":alias,"state":"withdrawn_or_no_longer_classified",
                    "last_observed_revision":rev.revision_id,"last_observed_sequence":rev.sequence,
                    "previous_status":"supported" if alias in prior["aliases"] else "uncertain",
                    "admitted_evidence_ids":sorted(evidence)}
        out["uncertain"]=sorted(set(out["uncertain"])|set(retired))
        out["retired_indications"]=[retired[a] for a in sorted(retired)]
        return out

class RetainedIdentityRegistry:
    """Read-only adapter over actual persisted R7 history, bounded prefix."""
    def __init__(self,registry,*,max_history=MAX_HISTORY):
        if type(max_history) is not int or not 1<=max_history<=MAX_HISTORY:
            raise ValueError("invalid history cap")
        self.registry=registry
        self.max_history=max_history
    def select(self,hierarchy_id,*,sequence=None,revision_id=None):
        rev,current=self.registry.select(hierarchy_id,sequence=sequence,revision_id=revision_id)
        if rev is None:return None,None
        prefix=[r for r in self.registry.history(hierarchy_id) if r.sequence<rev.sequence]
        if len(prefix)+1>self.max_history:
            # No partial historical audit or silent fallback.
            raise HistoryLimit("identity history cap")
        earlier=[]
        for prior in prefix:
            loaded,view=self.registry.select(hierarchy_id,revision_id=prior.revision_id)
            if loaded!=prior:raise ValueError("history revision mismatch")
            earlier.append((loaded,view))
        return rev,HistoricalIdentityView(current,earlier)

class HistoryLimit(RuntimeError):pass

class RetainedIdentityShadow:
    def __init__(self,schema,registry,*,max_history=MAX_HISTORY):
        from .identity_r7 import TemporalIdentityShadow
        self.base=TemporalIdentityShadow(schema,RetainedIdentityRegistry(registry,max_history=max_history))
    def propose(self,question,nav,**kwargs):
        try:return self.base.propose(question,nav,**kwargs)
        except HistoryLimit:
            return {"status":"unresolved","reason":"identity_history_cap","candidate":None,"operations":0,"admitted":False}
