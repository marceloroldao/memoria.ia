"""Counterfactual sensitivity to changing attributes. Never used for fitting."""
from dataclasses import replace
from itertools import product
from .mcn_object_history_continuity import Observation,propose


def guarded(rows,scope,before,after):
    """Retain a proposal only if masking either mutable field leaves it intact."""
    original=propose(rows,scope,before,after)
    for field in ("feature","keeper"):
        projected=[replace(r,**{field:None}) for r in rows]
        masked=propose(projected,scope,before,after)
        for decision,probe in zip(original,masked,strict=True):
            assert decision["observation"]==probe["observation"]
            if decision["status"]!="proposed_only":
                continue
            if (probe["status"]!="incomplete" or probe["prior_candidates"]!=[decision["prior"]]
                    or probe.get("possible_successors")!=[decision["observation"]]):
                decision.clear()
                decision.update(status="single_discriminator",observation=probe["observation"],
                                automatic_admission=False)
    return original


def test(policy):
    rows = []
    for distinct_feature,distinct_keeper,swap_feature,swap_keeper in product((False,True),repeat=4):
        if (swap_feature and not distinct_feature) or (swap_keeper and not distinct_keeper):
            continue
        a=Observation("ticket1","garage",1,"car","Kombi","rack","Ana","green")
        b=replace(a,source="ticket2",feature="awning" if distinct_feature else "rack",
                  keeper="Bia" if distinct_keeper else "Ana")
        c=replace(a,source="ticket4",sequence=2,color="black",
                  feature=b.feature if swap_feature else a.feature,keeper=b.keeper if swap_keeper else a.keeper)
        d=replace(b,source="ticket3",sequence=2,feature=a.feature if swap_feature else b.feature,
                  keeper=a.keeper if swap_keeper else b.keeper)
        truth={c.source:a.source,d.source:b.source}
        result=policy([d,b,a,c],"garage",1,2)
        wrong=sum(r["status"]=="proposed_only" and r["prior"]!=truth[r["observation"]] for r in result)
        right=sum(r["status"]=="proposed_only" and r["prior"]==truth[r["observation"]] for r in result)
        changed=swap_feature or swap_keeper
        if changed:
            blocked=policy([a,b,replace(c,interruption=True),replace(d,interruption=True)],"garage",1,2)
            assert all(x["status"]=="interrupted" for x in blocked)
        rows.append((changed,right,wrong,2-right-wrong))
    expected = ((6,0,2),(0,6,4)) if policy is propose else ((2,0,6),(0,2,8))
    for changed in (False,True):
        group=[x for x in rows if x[0]==changed]
        totals = tuple(sum(x[k] for x in group) for k in (1,2,3))
        assert totals==expected[int(changed)]
        print("changed",changed,"correct/wrong/abstain",totals)
    assert len(rows)==9


if __name__=="__main__":
    for policy in (propose,guarded):
        print(policy.__name__)
        test(policy)
