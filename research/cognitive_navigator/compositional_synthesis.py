"""Bounded program synthesis from primitive compositions, shadow only.

Enumerate syntax, retain every consistent expression, choose experiments by
output partition entropy. No teacher label meanings, no minimum-length guess
when surviving programs disagree. Syntactic uniform prior, not a truth model.
"""
from itertools import product,permutations
from collections import Counter
from math import log2
from .generated_experiments import OPS,apply as apply_fixed
from .induced_goal_procedures import encode,digest

PRIMITIVES=("sort","reverse","drop_first","drop_last","rotate_left","rotate_right","first2","last2")
FORMAT="mcn-compositional-synthesis-v1"
def execute(program,inputs):
    x=list(inputs)
    for op in program:
        if op=="sort":x=sorted(x)
        elif op=="reverse":x=x[::-1]
        elif op=="drop_first":x=x[1:]
        elif op=="drop_last":x=x[:-1]
        elif op=="rotate_left":x=x[1:]+x[:1]
        elif op=="rotate_right":x=x[-1:]+x[:-1]
        elif op=="first2":x=x[:2]
        elif op=="last2":x=x[-2:]
        else:raise ValueError("unknown primitive")
    return x

def grammar(depth=3):
    if type(depth) is not int or not 0<=depth<=3:raise ValueError("depth cap")
    # Cardinality is independent of coordinate values; exclude empty output
    # at minimum supported arity. No training/holdout answers used here.
    return tuple(p for d in range(depth+1) for p in product(PRIMITIVES,repeat=d) if execute(p,[0,1,2]))

def valid_inputs(a,arities=(3,4,5)):
    return isinstance(a,list) and len(a) in arities and all(type(v) is int and v>=0 for v in a) and len(set(a))==len(a)
def compile_library(rows,*,depth=3,mode="composed"):
    if mode not in ("composed","fixed") or len(rows)>128:raise ValueError("library bounds")
    programs=grammar(depth) if mode=="composed" else OPS
    run=execute if mode=="composed" else apply_fixed
    groups={}
    for row in rows:
        if set(row)!={"label","inputs","output","origin"} or not isinstance(row["label"],str) or not 0<len(row["label"])<=80:raise ValueError("invalid observation")
        a,b=row["inputs"],row["output"]
        if not valid_inputs(a,(3,4)) or not isinstance(b,list) or not 1<=len(b)<=len(a) or any(type(v) is not int for v in b) or len(set(b))!=len(b) or not set(b)<=set(a):raise ValueError("invalid observation coordinates")
        groups.setdefault(row["label"],[]).append(row)
    return {"format":FORMAT,"mode":mode,"depth":depth,"source_sha":digest(encode(rows)),"program_count":len(programs),
        "programs":[{"label":l,"hypotheses":[list(p) for p in programs if all(run(p,e["inputs"])==e["output"] for e in es)],
                     "origins":[e["origin"] for e in es]} for l,es in sorted(groups.items())]}

def partition(hypotheses,a):
    counts=Counter(tuple(execute(p,a)) for p in hypotheses);n=len(hypotheses)
    return -sum((v/n)*log2(v/n) for v in counts.values()) if n else 0.

def acquire(initial,allowed,teacher,*,budget=16):
    if not valid_inputs(allowed,(4,)) or type(budget) is not int or not 0<=budget<=32:raise ValueError("acquisition bounds")
    pool=[a for n in (3,4) for a in permutations(sorted(allowed),n)]
    rows=list(initial);used={(e["label"],tuple(e["inputs"])) for e in rows};events=[]
    for _ in range(budget):
        options=[]
        for p in compile_library(rows)["programs"]:
            h=p["hypotheses"]
            if len(h)<2:continue
            for a in pool:
                if (p["label"],a) in used:continue
                ig=partition(h,a)
                if ig>1e-12:options.append((ig,p["label"],a,len(h)))
        if not options:break
        ig,l,a,n=min(options,key=lambda o:(-o[0],o[1],len(o[2]),o[2]))
        used.add((l,a));event={"label":l,"inputs":list(a),"ig":ig,"before":n,"accepted":False}
        result=teacher(l,list(a))
        if result is None:event["reason"]="teacher_unavailable"
        elif result["label"]!=l or result["inputs"]!=list(a):event["reason"]="teacher_coordinate_mismatch"
        else:
            candidate=rows+[result]
            p=next(p for p in compile_library(candidate)["programs"] if p["label"]==l)
            rows=candidate;k=len(p["hypotheses"])
            event.update(accepted=True,observation=result,after=k,realized_bits=log2(n/k) if k else None)
        events.append(event)
    return {"observations":rows,"events":events,"library":compile_library(rows),"queries":len(events)}

class SynthesisShadow:
    def __init__(self,lib,rows,*,host_approved=False):
        if host_approved is not True:raise ValueError("host approval required")
        if encode(lib)!=encode(compile_library(rows,depth=lib["depth"],mode=lib["mode"])):raise ValueError("synthesis provenance mismatch")
        self.lib=lib
        self.run=execute if lib["mode"]=="composed" else apply_fixed
        self.programs={p["label"]:tuple(tuple(h) for h in p["hypotheses"]) for p in lib["programs"]}
    def predict(self,label,inputs,allowed):
        if not valid_inputs(inputs) or not set(inputs)<=set(allowed):return None,"invalid_coordinates"
        h=self.programs.get(label)
        if h is None:return None,"unknown_label"
        if not h:return None,"outside_algebra_or_conflict"
        outputs={tuple(self.run(p,inputs)) for p in h}
        if len(outputs)!=1:return None,"ambiguous_prediction"
        result=list(next(iter(outputs)))
        return (result,"unanimous_shadow") if result else (None,"empty_prediction")
