"""Experimental one-example procedural compilation; trusted host admission only.

Learns exact lexical templates from an externally validated execution. The
program contains no example-specific entity/value or occurrence identifiers.
It is not unrestricted language understanding, and never writes observations.
"""
import hashlib
import json
from memoria_resolutiva.textual import tokenize
from .m1 import canonical_json
from .evidence_path import RefinedNavigator,EvidenceContract

FORMAT="mcn-procedure-v1"
MAX_STAGES=6
MAX_WORDS=32

def compile_validated(question,stages,result,*,oracle_passed):
    if oracle_passed is not True or result.get("status")!="citation_checked":
        raise ValueError("external validation required")
    verification=result.get("metrics",{}).get("evidence_path",{})
    if verification.get("passed") is not True: raise ValueError("structural verification required")
    citations=result["citations"]
    words=[tuple(tokenize(c["quote"])) for c in citations]
    answer=tuple(tokenize(result["answer"]))
    bridges=verification.get("bridges",[])
    if not 2<=len(words)<=MAX_STAGES or len(stages)!=len(words) or len(bridges)!=len(words)-1:
        raise ValueError("invalid chain")
    if any(not w or len(w)>MAX_WORDS for w in words) or len(answer)!=1:
        raise ValueError("only bounded single-token result templates supported")
    variables=[]
    for i,bridge in enumerate(bridges):
        if len(bridge)!=1: raise ValueError("ambiguous bridge")
        token=bridge[0]
        if words[i].count(token)!=1 or words[i+1].count(token)!=1 or any(token in w for j,w in enumerate(words) if j not in (i,i+1)):
            raise ValueError("ambiguous variable positions")
        variables.append(token)
    if words[-1].count(answer[0])!=1 or any(answer[0] in w for w in words[:-1]):
        raise ValueError("ambiguous output position")
    variables.append(answer[0])
    if len(set(variables))!=len(variables): raise ValueError("non-distinct variables")
    bindings={v:"$"+str(i) for i,v in enumerate(variables)}
    program={"format":FORMAT,"question_tokens":tokenize(question),
             "stages":list(stages),"templates":[[bindings.get(t,t) for t in w] for w in words],
             "output":"$"+str(len(variables)-1)}
    validate(program)
    return program

def validate(program):
    if not isinstance(program,dict) or set(program)!={"format","question_tokens","stages","templates","output"} or program["format"]!=FORMAT:
        raise ValueError("invalid procedure format")
    stages=program["stages"];templates=program["templates"];q=program["question_tokens"]
    if not isinstance(q,list) or not q or len(q)>256 or any(not isinstance(w,str) or tokenize(w)!=[w] for w in q):
        raise ValueError("invalid question signature")
    if not isinstance(stages,list) or not isinstance(templates,list) or not 2<=len(stages)==len(templates)<=MAX_STAGES:
        raise ValueError("invalid stage count")
    if program["output"]!="$"+str(len(stages)-1): raise ValueError("invalid output")
    for i,(stage,template) in enumerate(zip(stages,templates)):
        if not isinstance(stage,str) or not 1<=len(tokenize(stage))<=4 or not set(tokenize(stage))<=set(q):
            raise ValueError("invalid stage terms")
        if not isinstance(template,list) or not 1<=len(template)<=MAX_WORDS:
            raise ValueError("invalid template")
        expected=({"$"+str(i-1)} if i else set())|{"$"+str(i)}
        found=[w for w in template if isinstance(w,str) and w.startswith("$")]
        if set(found)!=expected or len(found)!=len(expected): raise ValueError("invalid variable topology")
        if any(not isinstance(w,str) or (not w.startswith("$") and tokenize(w)!=[w]) for w in template):
            raise ValueError("invalid token")
        if not set(tokenize(stage))<=set(template): raise ValueError("stage not present in template")
    return program

def encode(program):
    return canonical_json(validate(program)).encode()

def save_program(persistence,program):
    # Explicit host call, no admission from model output alone.
    return persistence.store_bytes(encode(program))

def load_program(persistence,receipt):
    raw=persistence.load_bytes(receipt);program=validate(json.loads(raw))
    if encode(program)!=raw: raise ValueError("noncanonical procedure")
    return program

def run_program(program,question,nav,*,max_witnesses=64):
    validate(program)
    if tokenize(question)!=program["question_tokens"]:
        return {"status":"unresolved","reason":"question_signature_mismatch","answer":"","citations":[],"operations":0}
    contract=EvidenceContract(nav,question,program["stages"])
    paths=[({},[])]
    operations=0;reads=0
    def stop(reason,status="unresolved"):
        return {"status":status,"reason":reason,"answer":"","citations":[],"operations":operations,"witness_reads":reads}
    for stage,template in zip(program["stages"],program["templates"]):
        next_paths=[]
        for bound,citations in paths:
            # Conjunctive search anchored by observed bridge, never training entity.
            terms=list(dict.fromkeys(tokenize(stage)+[bound[w] for w in template if w in bound]))
            located=nav.refine_text(" ".join(terms));operations+=1
            if located["status"]=="bounded":return stop("candidate_cap")
            for candidate in located["matches"]:
                if reads>=max_witnesses:return stop("witness_cap")
                w=nav.witnesses(candidate["trajectory_id"]);operations+=1;reads+=1
                if w["status"]!="observed" or not isinstance(w.get("source_text"),str):
                    return stop("witness_unavailable")
                text=w["source_text"]
                tokens=tokenize(text)
                if len(tokens)!=len(template):continue
                new=dict(bound);ok=True
                for pattern,value in zip(template,tokens):
                    if pattern.startswith("$"):
                        if pattern in new and new[pattern]!=value:ok=False;break
                        new[pattern]=value
                    elif pattern!=value:ok=False;break
                if not ok or len(set(new.values()))!=len(new):continue
                if w["observation_id"] in {c["observation_id"] for c in citations}:continue
                next_paths.append((new,citations+[{"observation_id":w["observation_id"],"quote":text}]))
                if len(next_paths)>64:return stop("branch_cap")
        paths=next_paths
        if not paths:return stop("missing_template")
    # Fail closed on competing complete paths, even if answer values coincide.
    if len(paths)!=1:return stop("competing_paths","conflict")
    bound,citations=paths[0]
    value=bound[program["output"]]
    delivered={c["observation_id"]:c["quote"] for c in citations}
    check=contract.verify(value,citations,delivered)
    if not check["passed"]:return stop(check["reason"])
    # Preserve original spelling of the output token where uniquely identifiable.
    import re
    original=[s for s in re.findall(r"[\wÀ-ÿ]+",citations[-1]["quote"]) if tokenize(s)==[value]]
    if len(original)!=1:return stop("ambiguous_output_spelling")
    return {"status":"citation_checked","reason":"exact_template_path_not_semantic",
            "answer":original[0],"citations":citations,"operations":operations,"witness_reads":reads,
            "verification":check}
