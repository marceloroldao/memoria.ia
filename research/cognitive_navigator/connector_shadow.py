"""Context-bound connector substitution from validated minimal pairs.

One connector changes in an otherwise identical template and identical plan.
Transfer only that observed substitution within the SAME plan and slot order.
No chaining, no equivalence across temporal roles, no admission.
"""
import json
from .paraphrase_families import compile_families,FamilyShadow,parts,plan
from .induced_goal_procedures import encode,digest
from .goal_procedures import bind
from .separated_lexical_goals import SeparatedRouter

FORMAT="mcn-connector-shadow-v1"

def induce(programs,existing=(),blocked=()):
    if len(programs)>32:raise ValueError("source cap")
    blocked=set(blocked);exact={}
    for p in [*programs,*existing]:
        if p["pattern"] in exact and plan(exact[p["pattern"]])!=plan(p):blocked.add(p["pattern"])
        exact[p["pattern"]]=p
    rows=[(p,parts(p)) for p in programs if p["pattern"] not in blocked]
    rows=[(p,x) for p,x in rows if x is not None]
    evidence={}
    for i,(a,x) in enumerate(rows):
        for b,y in rows[i+1:]:
            if plan(a)!=plan(b) or len(x)!=len(y) or x[1::2]!=y[1::2]:continue
            # First connector only; whole rest of the sentence is identical.
            if x[2]==y[2] or x[:2]!=y[:2] or x[3:]!=y[3:]:continue
            key=encode({"plan":plan(a),"slots":x[1::2],"connectors":sorted([x[2],y[2]])})
            rec=evidence.setdefault(key,{"plan":plan(a),"slots":x[1::2],"connectors":sorted([x[2],y[2]]),"pairs":[]})
            rec["pairs"].append(sorted([a["name"],b["name"]]))
    proposals={}
    for rec in evidence.values():
        for p,x in rows:
            if plan(p)!=rec["plan"] or x[1::2]!=rec["slots"] or x[2] not in rec["connectors"]:continue
            y=list(x);y[2]=next(c for c in rec["connectors"] if c!=x[2])
            pattern="".join(y)
            if pattern in blocked:continue
            if pattern in exact:
                if plan(exact[pattern])!=plan(p):blocked.add(pattern)
                continue
            candidate={"pattern":pattern,**plan(p)}
            name=digest(encode(candidate))[:24]
            row=proposals.setdefault(pattern,{}).setdefault(name,{"name":name,**candidate,"origins":[]})
            row["origins"].append({"template":p["name"],"pairs":sorted(rec["pairs"])})
    for pattern,group in proposals.items():
        if len(group)!=1:blocked.add(pattern)
    candidates=[next(iter(g.values())) for p,g in sorted(proposals.items()) if p not in blocked]
    if len(candidates)>64:raise ValueError("candidate cap")
    return {"format":FORMAT,"parent_sha":digest(encode(programs)),"relations":[v for _,v in sorted(evidence.items())],
            "candidates":candidates,"conflicts":sorted(blocked)}

def compile_connectors(sources,*,host_approved=False):
    base,family=compile_families(sources,host_approved=host_approved)
    return base,family,induce(base["programs"],family["candidates"],family["conflicts"])

class ConnectorShadow(SeparatedRouter):
    def __init__(self,sources,lib,*,host_approved=False):
        base,family,expected=compile_connectors(sources,host_approved=host_approved)
        if encode(lib)!=encode(expected):raise ValueError("connector provenance mismatch")
        self.family=FamilyShadow(sources,family,host_approved=True)
        self.programs=tuple({k:v for k,v in p.items() if k!="origins"} for p in lib["candidates"])
        self.blocked=tuple(lib["conflicts"]);self.guard=True
    def run(self,question,tools):
        def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"provider_calls":0,"shadow":True}
        if any(bind(p,question) is not None for p in self.blocked):return fail("conflicting_connector_role")
        matches=[p for p in self.programs if bind(p["pattern"],question) is not None]
        others=[p for p in (*self.family.exact.programs,*self.family.programs) if bind(p["pattern"],question) is not None]
        if len(matches)+len(others)>1:return fail("ambiguous_connector")
        if not matches:return self.family.run(question,tools)
        return {**super().run(question,tools),"shadow":True,"admitted":False,"connector_transfer":True}
