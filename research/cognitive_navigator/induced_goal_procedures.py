"""Candidate slot induction from successful observable tool traces.

No named task/template annotations are consumed. The host supplies the
source cutoff, archive, validation oracle and approval. Exact surface
substitution and a bounded temporal algebra are NOT semantic understanding.
"""
import hashlib
import json
import re
from .m1 import canonical_json
from .goal_procedures import bind,fold,select_name
from .property_r8 import token
from .live_goal_protocol_ablation import score
from .separated_lexical_goals import SeparatedRouter

FORMAT="mcn-induced-goals-v1"
WORD=re.compile(r"[^\W_]+")

def digest(data):return hashlib.sha256(data).hexdigest()

def derive(question,trace,selected,cutoff):
    # selected contains only observed tool coordinates, not answer values.
    if not isinstance(question,str) or not 0<len(question.encode())<=2048 or type(cutoff) is not int or cutoff<0:
        raise ValueError("invalid source goal")
    q=question.strip().lower()
    if "{" in q or "}" in q or not 1<=len(selected)<=2 or not 1<=len(trace)<=4:
        raise ValueError("source bounds")
    words=list(WORD.finditer(q))
    kinds={p["tool"] for p in selected}
    if len(kinds)!=1 or not kinds<={"identity_at","property_at"}:raise ValueError("mixed final operations")
    kind=next(iter(kinds));fields={"entity","sequence"}|({"property"} if kind=="property_at" else set())
    if any(set(p["args"])!=fields for p in selected):raise ValueError("invalid source coordinates")
    entities={p["args"]["entity"] for p in selected}
    if len(entities)!=1:raise ValueError("multiple entities")
    entity=token(next(iter(entities)))
    props={p["args"]["property"] for p in selected} if kind=="property_at" else set()
    if kind=="property_at" and len(props)!=1:raise ValueError("multiple properties")
    prop=token(next(iter(props))) if props else None
    spans={};bindings={}
    def slot(name,value,accent=False):
        hits=[m for m in words if (fold(m.group())==fold(value) if accent else m.group()==value)]
        if len(hits)!=1 or hits[0].span() in spans:raise ValueError("ambiguous slot")
        m=hits[0];spans[m.span()]=name;bindings[name]=m.group()
    slot("entity",entity)
    if prop is not None:slot("property",prop,True)
    seqs=[p["args"]["sequence"] for p in selected]
    if any(type(s) is not int or not 0<=s<=cutoff for s in seqs) or len(set(seqs))!=len(seqs):
        raise ValueError("invalid source sequence")
    timelines=[t for t in trace if t["name"]=="timeline"]
    previous=None
    if timelines:
        if len(timelines)!=1 or timelines[0]["args"]!={"registry":"property"}:raise ValueError("unsupported timeline")
        history=timelines[0]["result"]["sequences"]
        if len(history)<2 or any(type(s) is not int or not 0<=s<=cutoff for s in history) or history!=sorted(set(history)):
            raise ValueError("invalid source timeline")
        previous=history[-2]
    refs={}
    explicit=[]
    for s in seqs:
        matches=[m for m in words if m.group()==str(s)]
        implicit=[x for x,y in (("$current",cutoff),("$previous",previous)) if s==y]
        if matches:
            if implicit or len(matches)!=1:raise ValueError("ambiguous temporal role")
            explicit.append((matches[0].start(),s))
        elif len(implicit)==1:refs[s]=implicit[0]
        else:raise ValueError("unbound temporal role")
    for j,(_,s) in enumerate(sorted(explicit),1):
        name="s"+str(j);slot(name,str(s));refs[s]="$"+name
    if any(m.group().isdecimal() and m.span() not in spans for m in words):raise ValueError("unbound number")
    if timelines and "$previous" not in refs.values():raise ValueError("unused timeline")
    if kind=="identity_at" and timelines:raise ValueError("unsupported identity timeline")
    pattern=q
    for (lo,hi),name in sorted(spans.items(),reverse=True):pattern=pattern[:lo]+"{"+name+"}"+pattern[hi:]
    if bind(pattern,question) is None:raise ValueError("invalid derived pattern")
    # Verify observed trace calls and their final packet projection. Vocabulary
    # discovery can occur after a call in the archive; execution uses the
    # already-validated host guard before each property coordinate.
    seen=[];handles=set();timeline_seen=False;discovery={}
    for t in trace:
        op=t["name"];a=t["args"]
        if op=="timeline":timeline_seen=True;continue
        if op not in (kind,"property_names_at") or a.get("entity")!=entity or a.get("sequence") not in refs:
            raise ValueError("unexpected trace call")
        s=a["sequence"]
        if refs[s]=="$previous" and not timeline_seen:raise ValueError("missing temporal dependency")
        if op=="property_names_at":
            if prop is None or set(a)!={"entity","sequence"} or s in discovery:raise ValueError("invalid discovery")
            discovery[s]=select_name(bindings["property"],t["result"])
            if discovery[s]!=prop:raise ValueError("lexical mismatch")
        else:
            if set(a)!=fields or (prop is not None and a["property"]!=prop) or t["handle"] in handles:
                raise ValueError("invalid trace coordinate")
            handles.add(t["handle"]);seen.append({"tool":op,"args":a})
    if len(seen)!=len(selected) or any(seen.count(p)!=1 for p in selected):raise ValueError("final trace mismatch")
    if prop is not None and bindings["property"]!=prop and any(discovery.get(s)!=prop for s in seqs):
        raise ValueError("missing lexical witness")
    # Project the selected observable action sequence, preserving execution
    # order and final order separately; vocabulary preflight is host policy.
    steps=[{"op":"timeline","args":{"registry":"property"}}] if timelines else []
    final=[]
    for p in seen:
        a={"entity":"$entity","sequence":refs[p["args"]["sequence"]]}
        if prop is not None:a["property"]="$property"
        steps.append({"op":kind,"args":a})
    for p in selected:final.append(seen.index(p)+(1 if timelines else 0))
    return {"pattern":pattern,"steps":steps,"final":final}

def propose(sources):
    candidates={};rejected=[];accepted=0
    for archive,arm,cutoff in sources:
        report=json.loads(archive);h=digest(archive)
        if report.get("logical_memory_unchanged") is not True:raise ValueError("source invariant")
        for ordinal,entry in enumerate(report["cases"]):
            a=entry["arms"][arm];c=entry["case"]
            origin={"sha":h,"ordinal":ordinal,"arm":arm}
            if not a["passed"] or a["status"]!="selected" or not a["packets"] or not score(a["packets"],c["goals"]):
                rejected.append({**origin,"reason":"unvalidated_or_empty_source"});continue
            try:
                p=derive(c["question"],a["trace"],[{k:v[k] for k in ("tool","args")} for v in a["packets"]],cutoff)
            except (ValueError,KeyError,TypeError) as e:
                rejected.append({**origin,"reason":str(e)});continue
            k=canonical_json(p);candidates.setdefault(k,{"program":p,"origins":[]})["origins"].append(origin);accepted+=1
    by_pattern={}
    for c in candidates.values():by_pattern.setdefault(c["program"]["pattern"],[]).append(c)
    programs=[]
    for pattern,group in sorted(by_pattern.items()):
        if len(group)!=1:
            rejected.extend({**o,"reason":"conflicting_programs"} for c in group for o in c["origins"]);continue
        c=group[0];p=c["program"]
        programs.append({"name":digest(canonical_json(p).encode())[:24],**p,"origins":c["origins"]})
    return {"format":FORMAT,"programs":programs,"accepted_source_traces":accepted,"rejected":rejected}

def encode(lib):return canonical_json(lib).encode()
def validate(lib,sources,*,host_approved=False):
    if host_approved is not True:raise ValueError("host approval required")
    if encode(lib)!=encode(propose(sources)):raise ValueError("induced provenance mismatch")
    if not 1<=len(lib["programs"])<=32:raise ValueError("induced library bounds")
    return lib

class InducedRouter(SeparatedRouter):
    def __init__(self,lib,sources,*,host_approved=False):
        lib=json.loads(encode(validate(lib,sources,host_approved=host_approved)))
        self.programs=tuple({k:v for k,v in p.items() if k!="origins"} for p in lib["programs"])
        self.guard=True
