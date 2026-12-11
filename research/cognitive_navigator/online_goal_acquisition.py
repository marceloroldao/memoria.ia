"""Experimental candidate admission: independent validation before a new snapshot.

The controller is supervised: trusted host supplies oracle and approval.
Validation suite is distinct from acquisition and holdout. A failed proposal
does not alter the parent. No automatic admission to the Memoria.ia core.
"""
import json
from .induced_goal_procedures import propose,encode,InducedRouter,digest
from .live_goal_protocol_ablation import score

def propose_one(sources,entry,cutoff,*,host_approved=False):
    if host_approved is not True:raise ValueError("host approval required")
    a=entry["arms"]["llm"]
    if not a["passed"] or not a["packets"] or not score(a["packets"],entry["case"]["goals"]):
        return None,"source_failed"
    archive=encode({"logical_memory_unchanged":True,"cases":[entry]})
    parent=propose(sources);extended=[*sources,(archive,"llm",cutoff)];child=propose(extended)
    old={p["name"]:p for p in parent["programs"]};new={p["name"]:p for p in child["programs"]}
    if not old.keys()<=new.keys() or any(new[k]!=v for k,v in old.items()):
        return None,"parent_changed_or_duplicate"
    if len(new)!=len(old)+1:return None,"no_unique_new_program"
    return (extended,child,archive),"candidate"

def validate_candidate(candidate,validation,*,host_approved=False):
    if host_approved is not True:raise ValueError("host approval required")
    sources,lib,_=candidate;router=InducedRouter(lib,sources,host_approved=True)
    outcomes=[]
    for c,make_tools in validation:
        out=router.run(c["question"],make_tools())
        ok=score(out["packets"],c["goals"]) if c["goals"] else not out["packets"]
        outcomes.append({"case":c,"result":out,"passed":ok})
    return bool(outcomes) and any(c["case"]["goals"] for c in outcomes) and all(c["passed"] for c in outcomes),outcomes

def persist(persistence,candidate,*,validated=False,host_approved=False):
    if validated is not True or host_approved is not True:raise ValueError("validation and approval required")
    sources,lib,archive=candidate
    receipt=persistence.store_bytes(encode(lib))
    return receipt
