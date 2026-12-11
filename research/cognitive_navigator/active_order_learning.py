"""Bounded curiosity: query selection by expected information gain.

The planner sees only question coordinates, modifier and candidate hypotheses.
Teacher results are supplied separately and independently validated by caller.
Uniform hypothesis prior; no probabilistic claims about world truth.
"""
from collections import Counter
from math import log2
from random import Random
from .induced_order_operators import apply,compile_operators,surface
from .induced_goal_procedures import encode,digest

def information(hypotheses,inputs):
    n=len(hypotheses)
    if n<2:return 0.0
    counts=Counter(tuple(apply(h,inputs)) for h in hypotheses)
    return -sum((v/n)*log2(v/n) for v in counts.values())

def eligible(rows,pool,used):
    lib=compile_operators(rows)
    pending={p["modifier"]:p for p in lib["programs"] if p["status"]=="ambiguous"}
    result=[]
    for q in pool:
        if q["id"] in used:continue
        s=surface(q["question"],q["cutoff"])
        if s is None or s["modifier"] not in pending:continue
        p=pending[s["modifier"]]
        result.append({"id":q["id"],"modifier":s["modifier"],"inputs":s["mentioned"],
                       "ig":information(p["hypotheses"],s["mentioned"]),
                       "same_orientation":(s["mentioned"][0]<s["mentioned"][1]) in p["orientations"]})
    return result

def acquire(initial,pool,teacher,*,policy="active",budget=6,seed=0):
    if policy not in ("active","random","repeat") or type(budget) is not int or not 0<=budget<=32:
        raise ValueError("invalid policy or budget")
    if len(pool)>128 or len({q["id"] for q in pool})!=len(pool) or any(set(q)!={"id","question","cutoff"} for q in pool):
        raise ValueError("invalid question pool")
    rows=list(initial);used=set();events=[];rng=Random(seed)
    for _ in range(budget):
        options=eligible(rows,pool,used)
        if policy=="active":
            options=sorted((q for q in options if q["ig"]>0),key=lambda q:(-q["ig"],q["id"]))
        elif policy=="repeat":options=sorted((q for q in options if q["same_orientation"]),key=lambda q:q["id"])
        else:options=sorted(options,key=lambda q:q["id"]);rng.shuffle(options)
        if not options:break
        q=options[0];used.add(q["id"])
        p=next(p for p in compile_operators(rows)["programs"] if p["modifier"]==q["modifier"])
        before=len(p["hypotheses"])
        result=teacher(q["id"])
        event={**q,"before":before,"accepted":False}
        if result is not None:
            if result["modifier"]!=q["modifier"] or result["inputs"]!=q["inputs"]:
                event["reason"]="teacher_coordinate_mismatch"
            else:
                # A validated contradictory demonstration is retained as
                # conflict, never silently outvoted. Caller authenticates source.
                candidate=rows+[result]
                after=next(p for p in compile_operators(candidate)["programs"] if p["modifier"]==q["modifier"])
                rows=candidate;event.update(accepted=True,observation=result,after=len(after["hypotheses"]),status=after["status"])
                event["realized_bits"]=log2(before)-log2(len(after["hypotheses"])) if after["hypotheses"] else None
        else:event["reason"]="teacher_unavailable_or_rejected"
        events.append(event)
    return {"policy":policy,"seed":seed,"budget":budget,"queries":len(events),"events":events,
            "observations":rows,"library":compile_operators(rows)}
