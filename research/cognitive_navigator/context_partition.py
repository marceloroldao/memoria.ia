"""Bounded context discovery from independently validated counterexamples.

Parent behavior is immutable. Predicate atoms are host supplied, but the
condition selecting the alternate program is inferred from observations.
All surviving hypotheses retained; complexity only weights experiment choice.
"""
from itertools import combinations,permutations
from collections import defaultdict
from math import log2
from .compositional_synthesis import grammar,execute,valid_inputs
from .domain_specialization import rank
from .induced_goal_procedures import encode,digest
from .live_goal_protocol_ablation import score

ATOMS=("n3","n4","n5","first_gt_last","first_lt_last","first_min","first_max","last_min","last_max","middle_min","middle_max","ascending","descending")
PREDICATES=((),)+tuple((a,) for a in ATOMS)+tuple(combinations(ATOMS,2))
PARENT=("sort",)
def features(a):
    return {"n3":len(a)==3,"n4":len(a)==4,"n5":len(a)==5,
            "first_gt_last":a[0]>a[-1],"first_lt_last":a[0]<a[-1],
            "first_min":a[0]==min(a),"first_max":a[0]==max(a),
            "last_min":a[-1]==min(a),"last_max":a[-1]==max(a),
            "middle_min":a[len(a)//2]==min(a),"middle_max":a[len(a)//2]==max(a),
            "ascending":a==sorted(a),"descending":a==sorted(a,reverse=True)}
def condition(p,a):
    f=features(a);return all(f[x] for x in p)
def checked(row,archive):
    if set(row)!={"label","inputs","output","origin"} or not valid_inputs(row["inputs"]):raise ValueError("invalid row")
    s=archive.get(row["origin"])
    if not s or digest(encode(s))!=row["origin"] or s["label"]!=row["label"] or s["inputs"]!=row["inputs"]:raise ValueError("source mismatch")
    packets=s["packets"]
    if not packets or not score(packets,s["goals"]):raise ValueError("invalid evidence")
    if any(p["tool"]!="property_at" or p["args"]["entity"]!=packets[0]["args"]["entity"] or p["args"]["property"]!=packets[0]["args"]["property"] for p in packets):raise ValueError("scope mismatch")
    y=[p["args"]["sequence"] for p in packets]
    if y!=row["output"] or len(set(y))!=len(y) or not set(y)<=set(row["inputs"]):raise ValueError("output mismatch")
def signature(p,a):
    return tuple(execute(p,a))
def predict_one(h,a):
    pred,alt=h
    return signature(alt if condition(pred,a) else PARENT,a)
def hypotheses(rows):
    # Parent and alternate can coincide on an input, so do not assume
    # a parent-compatible observation necessarily means predicate false.
    counter=[r for r in rows if execute(PARENT,r["inputs"])!=r["output"]]
    if not counter:return [((),PARENT)]
    alts=[p for p in grammar() if all(execute(p,r["inputs"])==r["output"] for r in counter)]
    preds=[p for p in PREDICATES if all(condition(p,r["inputs"]) for r in counter)]
    return [(p,q) for p in preds for q in alts if all(predict_one((p,q),r["inputs"])==tuple(r["output"]) for r in rows)]
def consensus(h,a):
    y={predict_one(x,a) for x in h}
    return list(next(iter(y))) if len(y)==1 and next(iter(y)) else None
def information(h,a):
    weights=defaultdict(float)
    for x in h:weights[predict_one(x,a)]+=2.**(-len(x[0]))
    n=sum(weights.values())
    return -sum(v/n*log2(v/n) for v in weights.values()) if n else 0.
def compile_context(rows,archive,challenge=None):
    if len(rows)>32 or len({r["label"] for r in rows})!=1:raise ValueError("row bounds")
    for r in rows:checked(r,archive)
    h=hypotheses(rows);state="conflict" if not h else "unvalidated"
    if challenge:
        checked(challenge,archive)
        if challenge["label"]!=rows[0]["label"] or rank(challenge["inputs"]) in {rank(r["inputs"]) for r in rows}:raise ValueError("invalid challenge")
        y=consensus(h,challenge["inputs"])
        state="validated_shadow" if y==challenge["output"] else "conflict"
    return {"label":rows[0]["label"],"state":state,"hypotheses":[[list(p),list(q)] for p,q in h],
            "origins":[r["origin"] for r in rows],"challenge":challenge["origin"] if challenge else None}
def acquire(label,allowed,teacher,archive,excluded,challenge_rank,budget=12):
    if not valid_inputs(allowed,(5,)) or not 2<=budget<=16:raise ValueError("bounds")
    seq=sorted(allowed);pool=[list(a) for n in (3,4,5) for a in permutations(seq[:n]) if rank(a) not in excluded and rank(a)!=challenge_rank]
    # Seed observations: a common reference and a contrasting configuration;
    # the rule itself is not supplied. All later experiments selected by IG.
    initial=[seq[:3],seq[::-1]]
    if any(rank(a) in excluded or rank(a)==challenge_rank for a in initial):raise ValueError("seed overlaps holdout")
    rows=[];events=[]
    for a in initial:
        r=teacher(label,a);checked(r,archive);rows.append(r)
    for _ in range(budget):
        h=hypotheses(rows)
        if not h:break
        used={rank(r["inputs"]) for r in rows}
        options=[(information(h,a),a) for a in pool if rank(a) not in used]
        if not options:break
        gain,a=min(options,key=lambda x:(-x[0],len(x[1]),x[1]))
        if gain<1e-10:break
        r=teacher(label,a);checked(r,archive);rows.append(r)
        events.append({"inputs":a,"ig":gain,"before":len(h),"after":len(hypotheses(rows))})
    challenge=None
    if hypotheses(rows):
        a=[seq[i] for i in challenge_rank]
        challenge=teacher(label,a)
    lib=compile_context(rows,archive,challenge)
    return {"rows":rows,"events":events,"challenge":challenge,"program":lib}
class ContextShadow:
    def __init__(self,run,archive,*,host_approved=False):
        if host_approved is not True:raise ValueError("approval required")
        p=compile_context(run["rows"],archive,run["challenge"])
        if encode(p)!=encode(run["program"]):raise ValueError("provenance mismatch")
        self.p=p
    def predict(self,a,allowed):
        if not valid_inputs(a) or not set(a)<=set(allowed):return None
        if self.p["state"]!="validated_shadow":return None
        return consensus(self.p["hypotheses"],a)
