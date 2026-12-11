"""Bounded host-authored intent algebra, independent of LLM selection.

Not learned grammar. Only complete recognized surfaces are supported.
Separate mentioned coordinates, selection cardinality, and presentation
order. Reorder only an exact complete set of independently fetched packets.
"""
import re
from .goal_procedures import select_name
from .property_r8 import token
from .induced_goal_procedures import encode,digest
from .temporal_raw_view import stamp,StaleRawView

FORMAT="mcn-goal-order-contract-v1"
PATTERN=re.compile(r"compare a investigação do (?P<property>[^\W_]+) (?:de|associado a) (?P<entity>[^\W_]+) na sequência (?P<a>[0-9]{1,15}) e na (?P<b>[0-9]{1,15}), (?P<modifier>[^.?!]+)\.")
MODIFIERS={"nessa ordem":"mentioned","em ordem inversa":"reverse","em ordem cronológica":"ascending",
           "do mais recente ao mais antigo":"descending","entregue apenas o primeiro estado mencionado":"first",
           "entregue apenas o segundo estado mencionado":"second","entregue apenas o estado mais antigo":"oldest",
           "entregue apenas o estado mais recente":"newest"}

def parse(question,cutoff):
    if not isinstance(question,str) or not 0<len(question.encode())<=2048:return None
    m=PATTERN.fullmatch(question.strip().lower())
    if not m:return None
    d=m.groupdict();mode=MODIFIERS.get(d["modifier"])
    if mode is None:return None
    a,b=int(d["a"]),int(d["b"])
    if a==b or max(a,b)>cutoff:raise ValueError("invalid_mentioned_coordinates")
    ordered={"mentioned":[a,b],"reverse":[b,a],"ascending":sorted([a,b]),"descending":sorted([a,b],reverse=True),
             "first":[a],"second":[b],"oldest":[min(a,b)],"newest":[max(a,b)]}[mode]
    return {"format":FORMAT,"entity":token(d["entity"]),"requested_property":token(d["property"]),
            "mentioned":[a,b],"selection":len(ordered),"order":mode,"delivery":ordered,"cutoff":cutoff}

def snapshot(tools):
    tools.resolver.view.assert_fresh();raw=tools.resolver.raw
    return (stamp(raw),raw.commitment,tools.identity.journal.index_path.read_bytes(),tools.properties.journal.index_path.read_bytes())

def coordinates(contract,tools):
    out=[]
    for s in contract["delivery"]:
        a={"entity":contract["entity"],"sequence":s}
        d=tools.call("property_names_at",a)
        if d["status"]!="labels_only":raise ValueError("canonical_vocabulary_unconfirmed")
        out.append({"tool":"property_at","args":{**a,"property":select_name(contract["requested_property"],d)}})
    return out

def projection(p):return {k:p[k] for k in ("tool","args")}

def arrange(packets,expected):
    """Reject missing/extra/duplicate/foreign coordinates; only reorder."""
    if len(packets)!=len(expected):raise ValueError("cardinality_mismatch")
    by={}
    for p in packets:
        k=encode(projection(p))
        if k in by:raise ValueError("duplicate_coordinate")
        if p.get("admitted") is not False or p.get("truth_verified") is not False:raise ValueError("invalid_epistemic_flags")
        by[k]=p
    if set(by)!={encode(e) for e in expected}:raise ValueError("coordinate_mismatch")
    return [by[encode(e)] for e in expected]

class OrderRouter:
    def run(self,question,tools):
        def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"provider_calls":0}
        try:
            c=parse(question,tools.cutoff)
            if c is None:return fail("unknown_or_ambiguous_intent")
            before=snapshot(tools);expected=coordinates(c,tools)
            handles=[tools.call(p["tool"],p["args"])["handle"] for p in expected]
            packets=arrange(tools.finish(handles),expected)
            if snapshot(tools)!=before:return fail("stale_intent_context")
        except (ValueError,KeyError,StaleRawView) as e:return fail(str(e))
        return {"status":"selected","reason":"bounded_intent_executed","packets":packets,"trace":tools.trace,
                "contract":c,"provider_calls":0,"admitted":False}

def validate_selection(question,packets,tools,*,expected_snapshot):
    """Postselection independent coordinate check on the same trusted snapshot.

    Does not fabricate missing packets or treat a valid coordinate as truth.
    Actual raw evidence checks remain in the original property adapter.
    """
    def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"reordered":False}
    try:
        c=parse(question,tools.cutoff)
        if c is None:return fail("unknown_or_ambiguous_intent")
        if snapshot(tools)!=expected_snapshot:return fail("stale_intent_context")
        expected=coordinates(c,tools)
        ordered=arrange(packets,expected)
        if snapshot(tools)!=expected_snapshot:return fail("stale_intent_context")
    except (ValueError,KeyError,StaleRawView) as e:return fail(str(e))
    return {"status":"selected","reason":"intent_selection_verified","packets":ordered,"trace":tools.trace,
            "contract":c,"reordered":list(map(projection,packets))!=list(map(projection,ordered))}
