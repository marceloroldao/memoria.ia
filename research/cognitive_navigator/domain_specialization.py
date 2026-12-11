"""Isolated arity-five specialization; never modifies the parent program.

A domain branch restarts search in the same bounded grammar, not merely
filters inherited hypotheses. Approval is host-controlled and shadow-only.
Receipt hashes bind teacher packets, not real-world truth or authentication.
"""
from itertools import permutations
from collections import Counter
from math import log2
from .compositional_synthesis import grammar,execute,valid_inputs,SynthesisShadow
from .live_goal_protocol_ablation import score
from .induced_goal_procedures import encode,digest
from .arity_certificate import DomainGate

RANKS=tuple(permutations(range(5)))
FORMAT="mcn-domain-specialization-v1"

def rank(a):
    order={x:i for i,x in enumerate(sorted(a))}
    return tuple(order[x] for x in a)

def verified(row,archive):
    if set(row)!={"label","inputs","output","origin"} or not valid_inputs(row["inputs"],(5,)):
        raise ValueError("invalid observation")
    s=archive.get(row["origin"])
    if not s or digest(encode(s))!=row["origin"] or s["label"]!=row["label"] or s["inputs"]!=row["inputs"]:
        raise ValueError("source mismatch")
    if not score(s["packets"],s["goals"]) or not s["packets"]:raise ValueError("unvalidated source")
    a=row["inputs"];p=s["packets"]
    if any(x["tool"]!="property_at" or x["args"]["entity"]!=p[0]["args"]["entity"] or x["args"]["property"]!=p[0]["args"]["property"] for x in p):
        raise ValueError("source scope mismatch")
    b=[x["args"]["sequence"] for x in p]
    if b!=row["output"] or len(set(b))!=len(b) or not set(b)<=set(a):raise ValueError("invalid output")

def compatible(rows):
    return [p for p in grammar() if all(execute(p,r["inputs"])==r["output"] for r in rows)]

def output(h,a):
    ys={tuple(execute(p,a)) for p in h}
    return list(next(iter(ys))) if len(ys)==1 and next(iter(ys)) else None

def equivalence(h):
    return len({tuple(tuple(execute(p,a)) for a in RANKS) for p in h})

def ig(h,a):
    n=len(h)
    if n<2:return 0.
    c=Counter(tuple(execute(p,a)) for p in h)
    return -sum(v/n*log2(v/n) for v in c.values())

def specialize(label,allowed,teacher,archive,*,excluded,challenge,budget=4):
    if not valid_inputs(allowed,(5,)) or type(budget) is not int or not 2<=budget<=8:raise ValueError("invalid bounds")
    if tuple(challenge) not in RANKS or tuple(challenge) in excluded:raise ValueError("invalid challenge")
    seq=sorted(allowed);pool=[list(seq[i] for i in q) for q in RANKS if q not in excluded and q!=tuple(challenge)]
    rows=[];events=[];used=set();h=compatible(rows)
    for _ in range(budget):
        if not h or len(rows)>=2 and equivalence(h)==1:break
        options=[a for a in pool if tuple(a) not in used]
        if not options:break
        a=min(options,key=lambda a:(-ig(h,a),a));used.add(tuple(a))
        before=len(h);gain=ig(h,a)
        r=teacher(label,a)
        if r is None:
            events.append({"inputs":a,"accepted":False,"reason":"teacher_unavailable"});continue
        verified(r,archive)
        if r["label"]!=label or r["inputs"]!=a:raise ValueError("teacher coordinate mismatch")
        rows.append(r);h=compatible(rows)
        events.append({"inputs":a,"accepted":True,"before":before,"after":len(h),"ig":gain})
    validation=None
    if h and len(rows)>=2 and equivalence(h)==1:
        a=[seq[i] for i in challenge];y=output(h,a);r=teacher(label,a)
        if r is not None:
            verified(r,archive)
            if r["label"]!=label or r["inputs"]!=a:raise ValueError("challenge coordinate mismatch")
            validation={"observation":r,"predicted":y,"matched":y==r["output"]}
    return {"label":label,"arity":5,"rows":rows,"events":events,"validation":validation}

def compile_branch(parent_sha,branches,archive):
    if len(branches)>16 or len({b["label"] for b in branches})!=len(branches):raise ValueError("branch cap")
    programs=[]
    for b in sorted(branches,key=lambda b:b["label"]):
        if b["arity"]!=5 or len(b["rows"])>8:raise ValueError("invalid domain")
        rows=b["rows"]
        for r in rows:
            verified(r,archive)
            if r["label"]!=b["label"]:raise ValueError("mixed label")
        h=compatible(rows);classes=equivalence(h);v=b["validation"]
        state="conflict" if not h else "unvalidated"
        if v is not None:
            r=v["observation"];verified(r,archive)
            if r["label"]!=b["label"] or rank(r["inputs"]) in {rank(x["inputs"]) for x in rows}:raise ValueError("nonindependent challenge")
            expected=output(h,r["inputs"])
            if expected!=v["predicted"] or v["matched"]!=(expected==r["output"]):raise ValueError("invalid validation receipt")
            if not v["matched"]:state="conflict"
            elif classes==1 and len({rank(x["inputs"]) for x in rows})>=2:state="validated_shadow"
        programs.append({"label":b["label"],"arity":5,"state":state,"semantic_classes":classes,
                         "hypotheses":[list(p) for p in h],"origins":[r["origin"] for r in rows]+([v["observation"]["origin"]] if v else [])})
    return {"format":FORMAT,"parent_sha":parent_sha,"source_sha":digest(encode(branches)),"programs":programs}

class SpecializedShadow:
    def __init__(self,parent,rows,lib,branches,archive,*,host_approved=False):
        self.parent=DomainGate(parent,rows,host_approved=host_approved)
        expected=compile_branch(digest(encode(parent)),branches,archive)
        if encode(lib)!=encode(expected):raise ValueError("branch provenance mismatch")
        self.programs={p["label"]:p for p in expected["programs"]}
    def predict(self,label,a,allowed):
        if not valid_inputs(a) or not set(a)<=set(allowed):return None,"invalid_coordinates"
        if len(a)!=5:return self.parent.predict(label,a,allowed)
        p=self.programs.get(label)
        if p is None:return None,"unvalidated_domain"
        if p["state"]!="validated_shadow":return None,p["state"]
        y=output(p["hypotheses"],a)
        return (y,"specialized_shadow") if y else (None,"ambiguous_prediction")
