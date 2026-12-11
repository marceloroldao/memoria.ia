"""Shadow-only conservative recombination of validated surface patterns.

This is structural recombination, not semantic equivalence. The complete
execution plan, slot order, and first inter-slot connector must match.
Preserve the whole tail of one source; never independently mix time words.
Candidates carry both source IDs and cannot be promoted by this module.
"""
import json
import re
from .induced_goal_procedures import propose,encode,digest,InducedRouter
from .goal_procedures import bind
from .separated_lexical_goals import SeparatedRouter

FORMAT="mcn-paraphrase-families-v1"
SLOTS=re.compile(r"({[a-z0-9]+})")

def plan(p):return {"steps":p["steps"],"final":p["final"]}

def parts(p):
    x=SLOTS.split(p["pattern"])
    if len(x)<5 or not x[0] or not x[2].strip():return None
    return x

def expand(programs,*,blocked=()):
    if len(programs)>32:raise ValueError("source family cap")
    blocked=set(blocked)
    exact={}
    groups={}
    for p in programs:
        pattern=p["pattern"]
        if pattern in exact and plan(exact[pattern])!=plan(p):blocked.add(pattern)
        exact[pattern]=p
        x=parts(p)
        if x is None:continue
        key=encode({"plan":plan(p),"slots":x[1::2],"connector":x[2]})
        groups.setdefault(key,[]).append((p,x))
    generated={}
    for group in groups.values():
        for a,x in group:
            for b,y in group:
                if a["name"]==b["name"] or x[0]==y[0]:continue
                if a["pattern"] in blocked or b["pattern"] in blocked:continue
                pattern=x[0]+"".join(y[1:])
                if pattern in exact or pattern in blocked:continue
                candidate={"pattern":pattern,**plan(a)}
                identity=digest(encode(candidate))[:24]
                pair=[a["name"],b["name"]]
                record=generated.setdefault(pattern,{})
                row=record.setdefault(identity,{"name":identity,**candidate,"parents":[]})
                if pair not in row["parents"]:row["parents"].append(pair)
    conflicts=sorted(p for p,g in generated.items() if len(g)!=1)
    candidates=[]
    for pattern,g in sorted(generated.items()):
        if pattern in conflicts:continue
        row=next(iter(g.values()));row["parents"].sort()
        candidates.append(row)
    if len(candidates)>64:raise ValueError("candidate family cap")
    return {"format":FORMAT,"parent_sha":digest(encode(programs)),"candidates":candidates,
            "conflicts":sorted(blocked|set(conflicts))}

def compile_families(sources,*,host_approved=False):
    if host_approved is not True:raise ValueError("host approval required")
    base=propose(sources)
    # Reconstruct every conflicting source surface excluded by propose().
    # Never silently regenerate a known conflicted pattern.
    blocked=set()
    from .induced_goal_procedures import derive
    from .live_goal_protocol_ablation import score
    for archive,arm,cutoff in sources:
        report=json.loads(archive);h=digest(archive)
        for reject in base["rejected"]:
            if reject["sha"]!=h or reject["arm"]!=arm or reject["reason"]!="conflicting_programs":continue
            entry=report["cases"][reject["ordinal"]];a=entry["arms"][arm];c=entry["case"]
            if not score(a["packets"],c["goals"]):raise ValueError("invalid conflict source")
            p=derive(c["question"],a["trace"],[{k:v[k] for k in ("tool","args")} for v in a["packets"]],cutoff)
            blocked.add(p["pattern"])
    lib=expand(base["programs"],blocked=blocked)
    return base,lib

class FamilyShadow(SeparatedRouter):
    def __init__(self,sources,lib,*,host_approved=False):
        base,expected=compile_families(sources,host_approved=host_approved)
        if encode(lib)!=encode(expected):raise ValueError("family provenance mismatch")
        self.exact=InducedRouter(base,sources,host_approved=True)
        self.programs=tuple({k:v for k,v in p.items() if k!="parents"} for p in lib["candidates"])
        self.blocked=tuple(lib["conflicts"])
        self.guard=True

    def run(self,question,tools):
        def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"provider_calls":0,"shadow":True}
        if any(bind(p,question) is not None for p in self.blocked):return fail("conflicting_temporal_or_procedural_role")
        exact_matches=[p for p in self.exact.programs if bind(p["pattern"],question) is not None]
        matches=[p for p in self.programs if bind(p["pattern"],question) is not None]
        if len(exact_matches)+len(matches)>1:return fail("ambiguous_family")
        if exact_matches:return {**self.exact.run(question,tools),"shadow":False}
        if not matches:return fail("unknown_goal")
        return {**super().run(question,tools),"shadow":True,"admitted":False}
