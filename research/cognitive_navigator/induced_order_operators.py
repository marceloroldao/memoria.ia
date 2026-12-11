"""Version-space induction over a finite host-supplied operator algebra.

The learner receives observed input/output sequences, not modifier meanings.
Surface parser and candidate algebra remain host-defined. Shadow only.
"""
import json
from .goal_order_contract import PATTERN,snapshot,coordinates,arrange,FORMAT
from .goal_procedures import fold
from .property_r8 import token
from .induced_goal_procedures import encode,digest
from .live_goal_protocol_ablation import score
from .temporal_raw_view import StaleRawView

FORMAT_LIB="mcn-induced-order-v1"
# Enumerate two coordinate bases, then all nonempty ordered selections.
OPERATORS=tuple((basis,indices) for basis in ("position","ascending") for indices in ((0,1),(1,0),(0,),(1,)))

def apply(op,inputs):
    basis,indices=op
    seq=list(inputs) if basis=="position" else sorted(inputs)
    return [seq[i] for i in indices]

def surface(question,cutoff):
    if not isinstance(question,str) or not 0<len(question.encode())<=2048:return None
    m=PATTERN.fullmatch(question.strip().lower())
    if not m:return None
    d=m.groupdict();a,b=int(d["a"]),int(d["b"])
    if a==b or max(a,b)>cutoff:raise ValueError("invalid_mentioned_coordinates")
    return {"entity":token(d["entity"]),"requested_property":token(d["property"]),
            "mentioned":[a,b],"modifier":d["modifier"],"cutoff":cutoff}

def observation(c,out,cutoff,origin):
    # Independent score must pass. No wrong LLM trace can become a teacher.
    if not c["goals"] or not score(out["packets"],c["goals"]):raise ValueError("source_not_validated")
    s=surface(c["question"],cutoff)
    if s is None:raise ValueError("unsupported_source")
    result=[]
    for p in out["packets"]:
        a=p["args"]
        if p["tool"]!="property_at" or a["entity"]!=s["entity"] or fold(a["property"])!=fold(s["requested_property"]):
            raise ValueError("source_coordinate_mismatch")
        result.append(a["sequence"])
    if not 1<=len(result)<=2 or len(set(result))!=len(result) or not set(result)<=set(s["mentioned"]):
        raise ValueError("invalid_source_output")
    return {"modifier":s["modifier"],"inputs":s["mentioned"],"output":result,"origin":origin}

def compile_operators(observations):
    if len(observations)>128:raise ValueError("observation cap")
    groups={}
    for e in observations:
        if set(e)!={"modifier","inputs","output","origin"} or not isinstance(e["modifier"],str) or not 0<len(e["modifier"])<=180:
            raise ValueError("invalid observation")
        a=e["inputs"];b=e["output"]
        if len(a)!=2 or any(type(s) is not int or s<0 for s in a) or a[0]==a[1] or not 1<=len(b)<=2 or any(type(s) is not int for s in b) or len(set(b))!=len(b) or not set(b)<=set(a):
            raise ValueError("invalid observation coordinates")
        groups.setdefault(e["modifier"],[]).append(e)
    programs=[]
    for mod,rows in sorted(groups.items()):
        compatible=[op for op in OPERATORS if all(apply(op,e["inputs"])==e["output"] for e in rows)]
        orientations=sorted({e["inputs"][0]<e["inputs"][1] for e in rows})
        status="conflict" if not compatible else "unique" if len(compatible)==1 and len(orientations)==2 else "ambiguous"
        programs.append({"modifier":mod,"hypotheses":[[op[0],list(op[1])] for op in compatible],
                         "orientations":orientations,"status":status,"origins":[e["origin"] for e in rows]})
    return {"format":FORMAT_LIB,"source_sha":digest(encode(observations)),"programs":programs}

class InducedOrderRouter:
    def __init__(self,lib,observations,*,host_approved=False):
        if host_approved is not True:raise ValueError("host approval required")
        if encode(lib)!=encode(compile_operators(observations)):raise ValueError("operator provenance mismatch")
        self.programs={p["modifier"]:p for p in json.loads(encode(lib))["programs"]}
    def run(self,question,tools):
        def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"provider_calls":0,"shadow":True}
        try:
            c=surface(question,tools.cutoff)
            if c is None or c["modifier"] not in self.programs:return fail("unknown_modifier")
            p=self.programs[c["modifier"]]
            if p["status"]!="unique":return fail("operator_"+p["status"])
            delivery=apply(p["hypotheses"][0],c["mentioned"])
            c.update(format=FORMAT,delivery=delivery,selection=len(delivery),order="induced")
            before=snapshot(tools);expected=coordinates(c,tools)
            handles=[tools.call(x["tool"],x["args"])["handle"] for x in expected]
            packets=arrange(tools.finish(handles),expected)
            if snapshot(tools)!=before:return fail("stale_intent_context")
        except (ValueError,KeyError,StaleRawView) as e:return fail(str(e))
        return {"status":"selected","reason":"induced_operator_executed","packets":packets,"trace":tools.trace,
                "provider_calls":0,"contract":c,"shadow":True,"admitted":False}
