"""Controlled two-car counterfactuals. Ground truth is not supplied to reconcile."""
from dataclasses import replace
from itertools import product
import json
from random import Random
from .mcn_object_history_continuity import Observation,propose
from .continuity_stress import guarded
from .mcn_object_history_transfer import Exchange,Report,reconcile

ORIGINS = ("desk","workshop")


def audit():
    rng=Random(327)
    totals={}
    def score(group,method,result,truth):
        counts=totals.setdefault(group,{}).setdefault(method,dict(correct=0,wrong=0,withheld=0))
        assert len(result)==len(truth)
        for item in result:
            assert not item["automatic_admission"]
            if item["status"]=="proposed_only":
                counts["correct" if item["prior"]==truth[item["observation"]] else "wrong"]+=1
            else:
                assert "prior" not in item
                counts["withheld"]+=1
    for f,k,sf,sk in product((False,True),repeat=4):
        if sf>f or sk>k:
            continue
        ids=[format(rng.getrandbits(96),"x") for _ in range(4)]
        a=Observation(ids[0],"garage",1,"car","Kombi","rack","Ana","green")
        b=replace(a,source=ids[1],feature="awning" if f else a.feature,keeper="Bia" if k else a.keeper)
        # Simulated reports from the intervention flags before the final observations.
        plan=tuple(Exchange(field,a.source,b.source) for field,swap in
                   (("feature",sf),("keeper",sk)) if swap)
        left=Report("garage",1,2,"desk","receipt-a",True,plan)
        right=Report("garage",1,2,"workshop","receipt-b",True,
                     tuple(Exchange(e.field,e.right,e.left) for e in reversed(plan)))
        c=replace(a,sequence=2,source=ids[2],feature=b.feature if sf else a.feature,
                  keeper=b.keeper if sk else a.keeper,color="black")
        d=replace(b,sequence=2,source=ids[3],feature=a.feature if sf else b.feature,
                  keeper=a.keeper if sk else b.keeper)
        truth={c.source:a.source,d.source:b.source}
        rows=[d,b,a,c]
        rng.shuffle(rows)
        def replay(reports,obs=rows):
            return reconcile(obs,reports,"garage",1,2,ORIGINS)
        group = "changed" if plan else "stable"
        score(group,"original",propose(rows,"garage",1,2),truth)
        score(group,"guarded",guarded(rows,"garage",1,2),truth)
        confirmed=replay([left,right])
        assert confirmed==replay([right,left,left],rows[::-1])
        score(group,"reported",confirmed,truth)
        assert all(x["status"]=="proposed_only" for x in confirmed) == bool(f or k)
        if not plan:
            continue
        empty_l,empty_r=replace(left,exchanges=()),replace(right,exchanges=())
        bad = {
          "absent":[], "duplicate":[left,left],
          "shared_receipt":[left,replace(right,receipt=left.receipt)],
          "conflict":[left,empty_r], "incomplete":[left,replace(right,complete=False)],
          "other_scope":[left,replace(right,scope="other")],
          "future":[left,replace(right,before=3,after=4)],
          "untrusted":[left,replace(right,origin="unknown")],
          "same_origin_conflict":[left,empty_l,right],
          "overlap":[replace(r,exchanges=plan+plan) for r in (left,right)],
          "later_handle":[replace(r,exchanges=(Exchange("keeper",a.source,d.source),)) for r in (left,right)],
          "invalid_field":[replace(r,exchanges=(Exchange("color",a.source,b.source),)) for r in (left,right)]}
        for name,reports in bad.items():
            out=replay(reports)
            assert all(x["status"]!="proposed_only" for x in out)
            score("invalid",name,out,truth)
        for name,obs in (("interrupted",[a,b,replace(c,interruption=True),d]),
                         ("missing_property",[a,b,replace(c,feature=None),d]),
                         ("missing_vehicle",[a,b,c])):
            out=replay([left,right],obs)
            assert out and all(x["status"]!="proposed_only" for x in out)
        # Shared error: both reports falsely assert an unchanged interval.
        score("changed","both_omit",replay([empty_l,empty_r]),truth)
    assert totals["changed"]["reported"]==dict(correct=10,wrong=0,withheld=0)
    assert totals["changed"]["both_omit"]==dict(correct=0,wrong=6,withheld=4)
    assert totals["stable"]["reported"]==dict(correct=6,wrong=0,withheld=2)
    # Same feature sets but incompatible group sizes in a three-car interval.
    triple=[a,b,replace(a,source="extra1"),replace(a,source="late1",sequence=2),
            replace(b,source="late2",sequence=2),replace(b,source="late3",sequence=2)]
    assert all(r["status"]=="inconsistent_projection" for r in replay([empty_l,empty_r],triple))
    return totals


if __name__=="__main__":
    print(json.dumps(audit(),sort_keys=True))
