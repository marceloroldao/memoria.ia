"""Conservative multi-example procedure family with stage-local alternatives.

No new semantic equivalence is inferred: each lexical alternative must come
from a host-validated full experience. Recombination is tested independently.
"""
import json
import re
from memoria_resolutiva.textual import tokenize
from .m1 import canonical_json
from .navigator import NavigationLimit
from .evidence_path import EvidenceContract
from .procedural_memory import validate

FORMAT="mcn-procedure-family-v1"
MAX_ALTERNATIVES=8
def validate_family(f):
    if not isinstance(f,dict) or set(f)!={"format","question_tokens","stages","alternatives","output"} or f["format"]!=FORMAT:
        raise ValueError("invalid family")
    alternatives=f["alternatives"]
    if not isinstance(alternatives,list) or len(alternatives)!=len(f["stages"]) or not 2<=len(alternatives)<=6:
        raise ValueError("invalid alternatives")
    for a in alternatives:
        if not isinstance(a,list) or not 1<=len(a)<=MAX_ALTERNATIVES or a!=sorted(a) or len({tuple(t) for t in a})!=len(a):
            raise ValueError("noncanonical alternatives")
    # Validate every template against its actual stage topology.
    baseline=[a[0] for a in alternatives]
    for i,a in enumerate(alternatives):
        for t in a:
            validate({"format":"mcn-procedure-v1","question_tokens":f["question_tokens"],"stages":f["stages"],
                      "templates":baseline[:i]+[t]+baseline[i+1:],"output":f["output"]})
    return f

def merge(programs):
    """Trusted host supplies individually compiled and approved programs."""
    if not programs: raise ValueError("empty family")
    first=validate(programs[0])
    keys=("question_tokens","stages","output")
    for p in programs:
        validate(p)
        if any(p[k]!=first[k] for k in keys): raise ValueError("incompatible contracts")
    f={"format":FORMAT,**{k:first[k] for k in keys},
       "alternatives":[[list(t) for t in sorted({tuple(p["templates"][i]) for p in programs})] for i in range(len(first["stages"]))]}
    return validate_family(f)

def encode_family(f): return canonical_json(validate_family(f)).encode()
def save_family(persistence,f): return persistence.store_bytes(encode_family(f))
def load_family(persistence,receipt):
    raw=persistence.load_bytes(receipt);f=validate_family(json.loads(raw))
    if encode_family(f)!=raw: raise ValueError("noncanonical family")
    return f

def replay(f,question,nav,*,max_operations=128,max_witnesses=64,max_paths=64,strict_candidates=False):
    validate_family(f)
    if not 1<=max_operations<=256 or not 1<=max_witnesses<=128 or not 1<=max_paths<=128:
        raise ValueError("invalid budgets")
    operations=0;reads=0
    def stop(reason,status="unresolved"):
        return {"status":status,"reason":reason,"answer":"","citations":[],"operations":operations,"witness_reads":reads}
    if tokenize(question)!=f["question_tokens"]: return stop("question_signature_mismatch")
    contract=EvidenceContract(nav,question,f["stages"])
    paths=[({},[])]
    cache={}
    try:
        for stage,alternatives in zip(f["stages"],f["alternatives"]):
            next_paths={}
            for bound,citations in paths:
                # Same stage and same incoming variable across alternatives.
                terms=list(dict.fromkeys(tokenize(stage)+[bound[w] for w in alternatives[0] if w in bound]))
                if operations>=max_operations:return stop("operation_cap")
                located=nav.refine_text(" ".join(terms));operations+=1
                if located["status"]=="bounded":return stop("candidate_cap")
                for candidate in located["matches"]:
                    tid=candidate["trajectory_id"]
                    if tid not in cache:
                        if operations>=max_operations or reads>=max_witnesses:return stop("witness_or_operation_cap")
                        cache[tid]=nav.witnesses(tid);operations+=1;reads+=1
                    w=cache[tid]
                    if w["status"]!="observed" or not isinstance(w.get("source_text"),str):return stop("witness_unavailable")
                    if w["observation_id"] in {c["observation_id"] for c in citations}:continue
                    text=w["source_text"];tokens=tokenize(text)
                    matched=False
                    for template in alternatives:
                        if len(tokens)!=len(template):continue
                        new=dict(bound);ok=True
                        for pattern,value in zip(template,tokens):
                            if pattern.startswith("$"):
                                if pattern in new and new[pattern]!=value:ok=False;break
                                new[pattern]=value
                            elif pattern!=value:ok=False;break
                        if not ok or len(set(new.values()))!=len(new):continue
                        matched=True
                        evidence=citations+[{"observation_id":w["observation_id"],"quote":text}]
                        key=canonical_json([new,[c["observation_id"] for c in evidence]])
                        next_paths[key]=(new,evidence)
                        if len(next_paths)>max_paths:return stop("branch_cap")
                    if strict_candidates and not matched:
                        return stop("unclassified_candidate")
            paths=list(next_paths.values())
            if not paths:return stop("missing_template")
    except NavigationLimit:return stop("navigator_budget")
    if len(paths)!=1:return stop("competing_paths","conflict")
    bound,citations=paths[0];value=bound[f["output"]]
    check=contract.verify(value,citations,{c["observation_id"]:c["quote"] for c in citations})
    if not check["passed"]:return stop(check["reason"])
    original=[s for s in re.findall(r"[\wÀ-ÿ]+",citations[-1]["quote"]) if tokenize(s)==[value]]
    if len(original)!=1:return stop("ambiguous_output_spelling")
    return {"status":"citation_checked","reason":"validated_lexical_family_path","answer":original[0],"citations":citations,
            "operations":operations,"witness_reads":reads,"verification":check}
