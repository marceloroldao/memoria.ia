"""Synthetic checks. The answer key never enters the continuity routine."""
from dataclasses import replace
from itertools import product
from random import Random
import json

from .mcn_object_history_continuity import Observation, propose


def test():
    a = Observation("a","garage",10,"car","Kombi","roof rack","Ana","green")
    b = replace(a,source="b",sequence=20,color="black")
    def result(*rows):
        return propose(rows,"garage",10,20)
    def status(expected,*rows):
        assert result(*rows)[0]["status"]==expected
    assert result(a,b)[0]["colors"]==["green","black"]
    assert result(a,a,b)==result(a,b)
    assert result(a,b,replace(a,source="foreign",scope="other"),
                  replace(a,source="future",sequence=40))==result(a,b)
    distinct = replace(a,source="c",feature="sunroof")
    status("proposed_only",a,b,distinct)
    status("ambiguous_predecessor",a,b,replace(a,source="c"))
    status("ambiguous_predecessor",a,b,replace(distinct,feature=None))
    status("ambiguous_successor",a,b,replace(b,source="c",keeper=None))
    status("interrupted",a,replace(b,interruption=True))
    status("no_candidate",replace(a,source_role="assistant"),b)
    status("no_candidate",a,replace(b,kind="bike"))
    assert result(a,replace(b,source_role="assistant"))==[]
    for key in ("keeper","model","feature"):
        status("no_candidate",a,replace(b,**{key:"changed"}))
        status("incomplete",a,replace(b,**{key:None}))
    for extra in (replace(a,color="red"),replace(a,sequence=15,source="middle")):
        try:
            result(a,b,extra)
        except ValueError:
            continue
        raise AssertionError("invalid history accepted")
    # Compare two cars, both with the same model. Opaque handles change at every step.
    rng = Random(20261217)
    # A chain remains a sequence of local hypotheses, never a transitive ID.
    c = replace(b,source="later",sequence=30,color="blue")
    assert propose([a,b,c],"garage",20,30)[0]["prior"]=="b"
    assert propose([a,b,replace(c,keeper="Bob")],"garage",20,30)[0]["status"]=="no_candidate"
    baseline = dict(correct=0,wrong=0,abstained=0)
    stats = dict(pairs=0,correct=0,wrong=0,abstained=0,repainted=0)
    for f,k,c1,c2,c3,c4 in product((False,True),(False,True),*([("green","black","blue")]*4)):
        ids = [f"{rng.getrandbits(80):020x}" for _ in range(4)]
        x = replace(a,source=ids[0],color=c1)
        y = replace(a,source=ids[1],feature="sunroof" if f else a.feature,
                    keeper="Bruno" if k else a.keeper,color=c2)
        p = replace(x,source=ids[2],color=c3,sequence=20)
        q = replace(y,source=ids[3],color=c4,sequence=20)
        expected = {p.source:x.source,q.source:y.source}
        for current in (p,q):
            same = [old for old in (x,y) if old.model==current.model and old.color==current.color]
            if len(same)==1:
                baseline["correct" if same[0].source==expected[current.source] else "wrong"]+=1
            else:
                baseline["abstained"]+=1
        rows = [x,y,p,q]
        rng.shuffle(rows)
        decisions = result(*rows)
        assert decisions==result(*reversed(rows))
        assert len(decisions)==2
        for d in decisions:
            stats["pairs"]+=1
            if d["status"]!="proposed_only":
                stats["abstained"]+=1
                assert not (f or k)
            else:
                assert f or k
                stats["correct" if d["prior"]==expected[d["observation"]] else "wrong"]+=1
                stats["repainted"]+=int(d["colors"][0]!=d["colors"][1])
    assert stats==dict(pairs=648,correct=486,wrong=0,abstained=162,repainted=324)
    # The identical input can describe a replacement by an indistinguishable vehicle.
    # Count the unavoidable false proposal explicitly, separately from closed-fleet tests.
    assert result(a,b)[0]["status"]=="proposed_only"
    print(json.dumps(dict(closed_fleet=stats,model_color_control=baseline,unobserved_replacement_false_proposals=1,
                          declared_replacement_blocked=1),sort_keys=True))


if __name__=="__main__":
    test()
