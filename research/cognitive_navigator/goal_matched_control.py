"""Hand-authored comparable capabilities, same host question grammar.

Does not read source traces or compiled program steps. Uses a proactive
vocabulary policy for each property coordinate, unlike literal trace replay.
"""
from .goal_procedures import ANNOTATIONS,bind,select_name

def hand_control(question,tools):
    matches=[(name,mode,b) for name,(pattern,mode) in ANNOTATIONS.items()
             if (b:=bind(pattern,question)) is not None]
    def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace}
    if len(matches)!=1:return fail("unknown_or_ambiguous_goal")
    name,mode,b=matches[0]
    if any(v>tools.cutoff for k,v in b.items() if k in ("s1","s2")):return fail("future_cutoff")
    try:
        if mode=="current":seqs=[tools.cutoff]
        elif mode=="previous":
            seqs=tools.call("timeline",{"registry":"property"})["sequences"]
            if len(seqs)<2:return fail("previous_revision_unavailable")
            seqs=[seqs[-2]]
        else:seqs=[b["s1"]]+([b["s2"]] if "s2" in b else [])
        handles=[]
        for s in seqs:
            args={"entity":b["entity"],"sequence":s}
            if "property" in b:
                names=tools.call("property_names_at",args)
                p=select_name(b["property"],names)
                out=tools.call("property_at",{**args,"property":p})
            else:out=tools.call("identity_at",args)
            handles.append(out["handle"])
        return {"status":"selected","packets":tools.finish(handles),"trace":tools.trace}
    except (ValueError,KeyError) as e:return fail(str(e))
