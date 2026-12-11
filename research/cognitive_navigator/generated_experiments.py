"""Active generation of bounded experiments over three/four distinct coordinates.
Host supplies a finite compositional language and allowed coordinates, not queries.
No teacher answers available to the planner. No admission or core modification.
"""
from itertools import permutations
from collections import Counter
from math import log2
from random import Random
from .induced_goal_procedures import encode,digest

MODES=("all","reverse","first","last","first2","last2","drop_first","drop_last","rotate_left","rotate_right")
OPS=tuple((basis,mode) for basis in ("position","ascending") for mode in MODES)

def apply(op,inputs):
    basis,mode=op
    x=list(inputs) if basis=="position" else sorted(inputs)
    return {"all":x,"reverse":x[::-1],"first":x[:1],"last":x[-1:],
            "first2":x[:2],"last2":x[-2:],"drop_first":x[1:],"drop_last":x[:-1],
            "rotate_left":x[1:]+x[:1],"rotate_right":x[-1:]+x[:-1]}[mode]

def compile_space(rows):
    if len(rows)>128:raise ValueError("observation cap")
    groups={}
    for row in rows:
        if set(row)!={"label","inputs","output","origin"}:raise ValueError("invalid observation fields")
        a,b=row["inputs"],row["output"]
        if not isinstance(row["label"],str) or not 0<len(row["label"])<=80 or len(a) not in (3,4) or any(type(x) is not int or x<0 for x in a+b) or len(set(a))!=len(a) or not 1<=len(b)<=len(a) or len(set(b))!=len(b) or not set(b)<=set(a):
            raise ValueError("invalid observation")
        groups.setdefault(row["label"],[]).append(row)
    programs=[]
    for label,examples in sorted(groups.items()):
        h=[list(op) for op in OPS if all(apply(op,e["inputs"])==e["output"] for e in examples)]
        programs.append({"label":label,"hypotheses":h,"status":"unique" if len(h)==1 else "conflict" if not h else "ambiguous",
                         "origins":[e["origin"] for e in examples]})
    return {"format":"mcn-generated-experiments-v1","source_sha":digest(encode(rows)),"programs":programs}

def information(h,inputs):
    if len(h)<2:return 0.
    counts=Counter(tuple(apply(op,inputs)) for op in h)
    return -sum((n/len(h))*log2(n/len(h)) for n in counts.values())

def generate(allowed,arities):
    if not 3<=len(allowed)<=6 or any(type(x) is not int or x<0 for x in allowed) or len(set(allowed))!=len(allowed):
        raise ValueError("invalid allowed coordinates")
    if not arities or any(x not in (3,4) or x>len(allowed) for x in arities):raise ValueError("invalid arity")
    return tuple(p for n in sorted(set(arities)) for p in permutations(sorted(allowed),n))

def learn(initial,allowed,teacher,*,policy="active",arities=(3,4),budget=12,seed=0):
    if policy not in ("active","random","cost_aware") or type(budget) is not int or not 0<=budget<=32:raise ValueError("invalid budget")
    pool=generate(allowed,arities)
    rows=list(initial);used={(e["label"],tuple(e["inputs"])) for e in rows};events=[];rng=Random(seed)
    for _ in range(budget):
        options=[]
        for p in compile_space(rows)["programs"]:
            if p["status"]!="ambiguous":continue
            for a in pool:
                if (p["label"],a) in used:continue
                ig=information(p["hypotheses"],a)
                # Declared experiment cost proxy: number of input coordinates.
                if policy=="random" or ig>0:
                    options.append((p["label"],a,ig,len(p["hypotheses"])))
        if not options:break
        if policy=="random":choice=rng.choice(options)
        else:choice=min(options,key=lambda o:(-(o[2]/len(o[1]) if policy=="cost_aware" else o[2]),o[0],len(o[1]),o[1]))
        label,a,ig,n=choice;used.add((label,a));event={"label":label,"inputs":list(a),"ig":ig,"cost":len(a),"before":n,"accepted":False}
        result=teacher(label,list(a))
        if result is None:event["reason"]="teacher_unavailable_or_rejected"
        elif result["label"]!=label or result["inputs"]!=list(a):event["reason"]="teacher_coordinate_mismatch"
        else:
            candidate=rows+[result];p=next(p for p in compile_space(candidate)["programs"] if p["label"]==label)
            rows=candidate;event.update(accepted=True,observation=result,status=p["status"],after=len(p["hypotheses"]),
                                        realized_bits=log2(n)-log2(len(p["hypotheses"])) if p["hypotheses"] else None)
        events.append(event)
    return {"policy":policy,"arities":list(arities),"budget":budget,"events":events,"observations":rows,"library":compile_space(rows),
            "queries":len(events),"cost":sum(e["cost"] for e in events),"generated_tuples":len(pool)}

def resolve(lib,rows,label,inputs):
    if encode(lib)!=encode(compile_space(rows)):raise ValueError("operator provenance mismatch")
    if len(inputs) not in (3,4) or any(type(x) is not int or x<0 for x in inputs) or len(set(inputs))!=len(inputs):return None
    p=next((p for p in lib["programs"] if p["label"]==label),None)
    return apply(p["hypotheses"][0],inputs) if p and p["status"]=="unique" else None
