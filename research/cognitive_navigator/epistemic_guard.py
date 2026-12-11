"""Research-only epistemic screening of shadow proposals, no fact admission.

Exact declarative surface form and bounded entity-linked coverage, not a
semantic speech-act classifier or truth verifier. Unknown linked evidence
blocks the hypothesis; entity aliases and implicit references can evade it.
"""
import re
from memoria_resolutiva.textual import tokenize
from .navigator import NavigationLimit
from .skill_transfer import instantiate
from .shadow_transfer import ShadowTransfer

def surface_kind(text):
    if not isinstance(text,str) or not text:return "unknown"
    if "?" in text or "？" in text:return "interrogative_marker"
    # Restrictive grammar: words separated by ordinary spaces, final period.
    # Quotes, punctuation, multi-sentence text, and unmarked utterances abstain.
    if re.fullmatch(r"[\wÀ-ÿ]+(?: +[\wÀ-ÿ]+)*\.",text):
        return "declarative_surface"
    return "unclassified_surface"

def recover_bindings(family,citations):
    if len(citations)!=len(family["alternatives"]):return None
    paths=[{}]
    for alternatives,c in zip(family["alternatives"],citations):
        tokens=tokenize(c["quote"]);next_paths={}
        for bound in paths:
            for template in alternatives:
                if len(tokens)!=len(template):continue
                new=dict(bound);ok=True
                for pattern,value in zip(template,tokens):
                    if pattern.startswith("$"):
                        if pattern in new and new[pattern]!=value:ok=False;break
                        new[pattern]=value
                    elif pattern!=value:ok=False;break
                if ok and len(set(new.values()))==len(new):
                    next_paths[tuple(sorted(new.items()))]=new
        paths=list(next_paths.values())
        if len(paths)>64 or not paths:return None
    return paths[0] if len(paths)==1 else None

class EpistemicShadow:
    """Conservative opt-in wrapper over the previous unguarded shadow router.

    Audits every retrieved occurrence containing the exact bound entity token,
    regardless of property word. Only the candidate's cited occurrences are
    considered classified; any extra occurrence is a reason to abstain. This
    intentionally sacrifices recall; it is not an equivalence or conflict proof.
    """
    def __init__(self,schema,*,identity_view=None):
        self.base=ShadowTransfer(schema,guarded=False)
        self.identity_view=identity_view
    def propose(self,question,nav,*,max_audit_reads=64,max_operations=128):
        if not 1<=max_audit_reads<=128 or not 1<=max_operations<=256:
            raise ValueError("invalid epistemic budget")
        start=len(nav.audit) if nav is not None else 0
        proposal=self.base.propose(question,nav,max_operations=max_operations)
        if proposal["status"]!="hypothesis":return proposal
        family=instantiate(self.base.schema,proposal["bindings"])
        citations=proposal["candidate"]["citations"]
        inspected=[];searches=[];reads=0;identity_audit=[]
        def operations():return len(nav.audit)-start
        def stop(reason,**details):
            return {"status":"unresolved","reason":reason,"candidate":None,"admitted":False,
                    "bindings":proposal["bindings"],"operations":operations(),
                    "epistemic_audit":{"searches":searches,"inspected":inspected,"reads":reads,"identity":identity_audit,**details}}
        for c in citations:
            kind=surface_kind(c["quote"])
            if kind!="declarative_surface":
                return stop("nondeclarative_or_unknown_surface",surface_kind=kind,observation_id=c["observation_id"])
        bound=recover_bindings(family,citations)
        if bound is None:return stop("ambiguous_binding")
        entities=[bound["$"+str(i)] for i in range(len(family["alternatives"])-1)]
        direct_entities=set(entities)
        if self.identity_view is not None:
            if self.identity_view.hierarchy_id!=nav._hierarchy:return stop("identity_scope_mismatch")
            for entity in tuple(entities):
                resolution=self.identity_view.resolve(entity)
                identity_audit.append(resolution)
                if resolution["uncertain"]:return stop("identity_uncertain")
                entities.extend(resolution["aliases"])
            entities=list(dict.fromkeys(entities))
        expected={c["observation_id"]:c["quote"] for c in citations}
        seen=set();cache={}
        try:
            for entity in entities:
                if operations()>=max_operations:return stop("operation_cap")
                result=nav.refine_text(entity)
                searches.append({"entity":entity,"status":result["status"],"matches":len(result["matches"])})
                if result["status"]=="unresolved" and entity not in direct_entities:continue
                if result["status"]!="candidates":return stop("entity_coverage_unavailable")
                for hit in result["matches"]:
                    tid=hit["trajectory_id"]
                    if tid not in cache:
                        if reads>=max_audit_reads or operations()>=max_operations:return stop("audit_budget")
                        cache[tid]=nav.witnesses(tid);reads+=1
                    w=cache[tid]
                    if w["status"]!="observed" or not isinstance(w.get("source_text"),str):
                        return stop("audit_witness_unavailable")
                    text=w["source_text"];oid=w["observation_id"]
                    if entity not in tokenize(text):return stop("entity_token_mismatch")
                    inspected.append({"observation_id":oid,"surface_kind":surface_kind(text),"entity":entity})
                    if oid not in expected:return stop("unclassified_entity_occurrence",observation_id=oid)
                    if expected[oid]!=text:return stop("audit_quote_mismatch")
                    seen.add(oid)
        except NavigationLimit:return stop("navigator_budget")
        if seen!=set(expected):return stop("incomplete_entity_coverage")
        return {**proposal,"reason":"bounded_entity_audit_passed_not_truth","operations":operations(),
                "epistemic_audit":{"searches":searches,"inspected":inspected,"reads":reads,
                                    "identity":identity_audit,"scope":"exact_entity_tokens_and_direct_r6" if self.identity_view is not None else "exact_entity_tokens_only","truth_verified":False}}
