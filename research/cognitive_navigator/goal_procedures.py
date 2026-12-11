"""Supervised compilation of successful observable goal navigation traces.

Exact anchored question templates are host annotations, NOT learned semantics.
Programs contain actions/slot references only, never source answers.
"""
import hashlib
import json
import re
import unicodedata
from .m1 import canonical_json
from .property_r8 import token
from .live_goal_protocol_ablation import score

FORMAT="mcn-goal-procedures-v1"
SLOTS={"entity","property","s1","s2"}
ALLOWED={"identity_at","property_at","property_names_at","timeline"}
# Explicit host annotations of source question roles and temporal semantics.
# No target identifiers, target answers or target revision numbers.
ANNOTATIONS={
 "identity":("na sequência {s1}, quais outros identificadores estavam sustentados como equivalentes a {entity}?","explicit"),
 "historical_property":("recupere o {property} de {entity} conforme a memória admitida na sequência {s1}.","explicit"),
 "relative_revision":("qual era o resultado da investigação do {property} de {entity} na revisão de propriedades imediatamente anterior à última? descubra a sequência no histórico.","previous"),
 "compare":("compare a investigação do {property} de {entity} na sequência {s1} e na {s2}, nessa ordem.","explicit"),
 "retired_identity":("hoje, a memória ainda sustenta equivalências para {entity}, ou há indícios retirados?","current"),
 "uncertain_property":("determine o {property} atual de {entity} se as evidências permitirem.","current"),
 "other_domain":("qual {property} está registrado para {entity} no estado atual?","current"),
 "missing":("qual é o {property} de {entity} no estado atual?","current"),
}

def bind(pattern,question):
    if not isinstance(question,str) or not 0<len(question.encode())<=2048:return None
    parts=re.split(r"({[a-z0-9]+})",pattern)
    seen=set();regex=[]
    for p in parts:
        if p.startswith("{"):
            k=p[1:-1]
            if k not in SLOTS or k in seen:raise ValueError("invalid slot")
            seen.add(k)
            regex.append("(?P<"+k+">"+(r"[0-9]{1,15}" if k.startswith("s") else r"[^\W_]+")+ ")")
        else:regex.append(re.escape(p))
    m=re.fullmatch("".join(regex),question.strip().lower())
    if not m:return None
    out={k:int(v) if k.startswith("s") else token(v) for k,v in m.groupdict().items()}
    return out

def fold(word):
    return "".join(c for c in unicodedata.normalize("NFD",word) if unicodedata.category(c)!="Mn")

def select_name(requested,result):
    # Local discovery only; no global accent normalization or equivalence.
    labels=result["property_names"]
    matches=[p for p in labels if fold(p)==fold(requested)]
    if len(matches)>1:raise ValueError("ambiguous_vocabulary")
    if result["status"]=="labels_only" and matches:return matches[0]
    if result["status"]=="labels_only" or result["reason"]=="identity_uncertain":return requested
    raise ValueError("vocabulary_unavailable")

def compile_library(report,*,source_sha,host_approved=False):
    if host_approved is not True:raise ValueError("explicit supervision required")
    if not report.get("logical_memory_unchanged"):raise ValueError("source memory invariant")
    programs=[]
    for entry in report["cases"]:
        case=entry["case"];name=case["name"];arm=entry["arms"]["vocabulary"]
        if name not in ANNOTATIONS or not arm["passed"] or arm["status"]!="selected" or not score(arm["packets"],case["goals"]):
            raise ValueError("unvalidated source trace")
        pattern,mode=ANNOTATIONS[name];b=bind(pattern,case["question"])
        if b is None:raise ValueError("annotation mismatch")
        steps=[];known={};vocab=None;previous=None
        for step in arm["trace"]:
            op=step["name"];args=step["args"]
            if op not in ALLOWED:raise ValueError("invalid source operation")
            if op=="timeline":
                if mode!="previous" or args!={"registry":"property"} or previous is not None:raise ValueError("unexpected timeline")
                seqs=step["result"]["sequences"]
                if len(seqs)<2 or seqs!=sorted(set(seqs)):raise ValueError("invalid source timeline")
                previous=seqs[-2];steps.append({"op":op,"args":{"registry":"property"}});continue
            if args["entity"]!=b["entity"]:raise ValueError("source entity mismatch")
            s=args["sequence"]
            if mode=="current":ref="$current";expected=40
            elif mode=="previous":ref="$previous";expected=previous
            elif s==b["s1"]:ref="$s1";expected=b["s1"]
            elif s==b.get("s2"):ref="$s2";expected=b["s2"]
            else:raise ValueError("source sequence mismatch")
            if s!=expected:raise ValueError("source coordinate mismatch")
            a={"entity":"$entity","sequence":ref}
            if op=="property_names_at":
                vocab=select_name(b["property"],step["result"])
            if op=="property_at":
                p=vocab if vocab is not None else b["property"]
                if args["property"]!=p:raise ValueError("source property mismatch")
                a["property"]="$discovered" if vocab is not None else "$property"
            if op in ("property_at","identity_at"):
                handle=step["handle"]
                if handle in known:raise ValueError("duplicate source handle")
                known[handle]=(len(steps),op,args)
            steps.append({"op":op,"args":a})
        final=[]
        # Archive has projected packets in final order, not hidden reasoning.
        for packet in arm["packets"]:
            matches=[k for k,(idx,op,args) in known.items() if op==packet["tool"] and args==packet["args"]]
            if len(matches)!=1:raise ValueError("ambiguous source packet")
            final.append(known[matches[0]][0])
        program={"name":name,"pattern":pattern,"steps":steps,"final":final}
        programs.append(program)
    lib={"format":FORMAT,"source_sha":source_sha,"programs":sorted(programs,key=lambda p:p["name"])}
    return validate(lib)

def validate(lib):
    if not isinstance(lib,dict) or set(lib)!={"format","source_sha","programs"} or lib["format"]!=FORMAT or not re.fullmatch("[0-9a-f]{64}",lib["source_sha"]):
        raise ValueError("invalid library")
    names=[]
    for p in lib["programs"]:
        if set(p)!={"name","pattern","steps","final"} or p["name"] not in ANNOTATIONS or p["pattern"]!=ANNOTATIONS[p["name"]][0]:
            raise ValueError("unapproved pattern")
        names.append(p["name"])
        if not 1<=len(p["steps"])<=3 or not 1<=len(p["final"])<=2 or len(set(p["final"]))!=len(p["final"]):
            raise ValueError("invalid program bounds")
        prior=set()
        for step in p["steps"]:
            if set(step)!={"op","args"} or step["op"] not in ALLOWED:raise ValueError("invalid step")
            op=step["op"];a=step["args"]
            if op=="timeline":
                if a!={"registry":"property"}:raise ValueError("invalid timeline")
            else:
                if set(a)!=({"entity","sequence","property"} if op=="property_at" else {"entity","sequence"}) or a["entity"]!="$entity" or a["sequence"] not in ("$s1","$s2","$current","$previous"):
                    raise ValueError("invalid coordinates")
                if a["sequence"]=="$previous" and "timeline" not in prior:raise ValueError("missing timeline dependency")
                if op=="property_at" and (a["property"] not in ("$property","$discovered") or a["property"]=="$discovered" and "property_names_at" not in prior):
                    raise ValueError("missing property dependency")
            prior.add(op)
        if any(type(i) is not int or not 0<=i<len(p["steps"]) or p["steps"][i]["op"] not in ("identity_at","property_at") for i in p["final"]):
            raise ValueError("invalid final")
    if not names or names!=sorted(set(names)):raise ValueError("invalid program order")
    return lib

def encode(lib):return canonical_json(validate(lib)).encode()
def save(persistence,lib):return persistence.store_bytes(encode(lib))
def load(persistence,receipt):
    raw=persistence.load_bytes(receipt);lib=validate(json.loads(raw))
    if encode(lib)!=raw:raise ValueError("noncanonical library")
    return lib

class GoalProcedureRouter:
    def __init__(self,lib):self.lib=json.loads(encode(lib))
    def run(self,question,tools):
        matches=[(p,b) for p in self.lib["programs"] if (b:=bind(p["pattern"],question)) is not None]
        def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"provider_calls":0}
        if len(matches)!=1:return fail("unknown_goal" if not matches else "ambiguous_goal")
        p,b=matches[0];b["current"]=tools.cutoff
        if any(v>tools.cutoff for k,v in b.items() if k in ("s1","s2")):return fail("future_cutoff")
        handles={};queried=[]
        try:
            for idx,step in enumerate(p["steps"]):
                op=step["op"];a={k:b[v[1:]] if v.startswith("$") else v for k,v in step["args"].items()}
                out=tools.call(op,a)
                if op=="timeline":
                    seqs=out["sequences"]
                    if len(seqs)<2:return fail("previous_revision_unavailable")
                    if seqs!=sorted(set(seqs)) or seqs[-1]>tools.cutoff:return fail("invalid_timeline")
                    b["previous"]=seqs[-2]
                elif op=="property_names_at":
                    b["discovered"]=select_name(b["property"],out)
                    # A later discovery that changes a previously queried
                    # identifier is a new procedure, not a successful replay.
                    if queried and any(x!=b["discovered"] for x in queried):return fail("new_vocabulary_requires_replan")
                else:
                    handles[idx]=out["handle"]
                    if op=="property_at":queried.append(a["property"])
            packets=tools.finish([handles[i] for i in p["final"]])
        except (ValueError,KeyError) as e:return fail(str(e) if str(e) in ("ambiguous_vocabulary","vocabulary_unavailable") else "procedure_contract_failed")
        return {"status":"selected","reason":"validated_procedure_replayed","packets":packets,"trace":tools.trace,
                "provider_calls":0,"skill":p["name"]}
