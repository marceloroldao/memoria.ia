"""Paired replay using the original two-car fixtures and a separate simulated sensor."""
from collections import Counter
from dataclasses import replace
from itertools import product
from random import Random
from .mcn_object_history_continuity import Observation
from .mcn_object_history_transfer import Exchange, Report, reconcile
from .continuity_witness import Reading, verify


def audit():
    ids, marks = Random(327), Random(771)
    scores = {}
    def score(label, result, truth):
        bucket = scores.setdefault(label, Counter())
        assert len(result) == 2
        for p in result:
            assert not p["automatic_admission"]
            if p["status"] == "proposed_only":
                bucket["correct" if truth[p["observation"]] == p["prior"] else "wrong"] += 1
            else:
                assert "prior" not in p
                bucket["withheld"] += 1

    for f, k, sf, sk in product((False, True), repeat=4):
        if sf > f or sk > k:
            continue
        handles = [format(ids.getrandbits(96), "x") for _ in range(4)]
        # Marks belong to physical slots before any intervention, never to a report.
        tags = [str(marks.getrandbits(80)) for _ in range(2)]
        scans = [Reading("garage", 1+i//2, h, "reader", "scan-"+h, tags[i%2])
                 for i, h in enumerate(handles)]
        a = Observation(handles[0], "garage", 1, "car", "Kombi", "rack", "Ana", "green")
        b = replace(a, source=handles[1], feature="awning" if f else a.feature,
                    keeper="Bia" if k else a.keeper)
        c = replace(a, sequence=2, source=handles[2], feature=b.feature if sf else a.feature,
                    keeper=b.keeper if sk else a.keeper, color="black")
        d = replace(b, sequence=2, source=handles[3], feature=a.feature if sf else b.feature,
                    keeper=a.keeper if sk else b.keeper)
        rows = [d,b,a,c]
        ids.shuffle(rows)
        truth = {c.source:a.source, d.source:b.source}
        events = tuple(Exchange(field,a.source,b.source) for field,swap in
                       (("feature",sf),("keeper",sk)) if swap)
        origins = ("desk","workshop")
        reports = [Report("garage",1,2,o,"proof-"+o,True,events) for o in origins]
        def run(batch, data, obs=rows):
            return verify(obs,batch,"garage",1,2,origins,"reader",
                          lambda scope,seq,source,sensor: data.get(source, []))
        data = {s.source:[s] for s in scans}
        out = run(reports,data)
        assert out == run(reports[::-1],{h:v*2 for h,v in data.items()},rows[::-1])
        score("valid" if events else "stable",out,truth)
        if not events:
            continue
        omitted = [replace(r,exchanges=()) for r in reports]
        score("original_omission",reconcile(rows,omitted,"garage",1,2,origins),truth)
        guarded = run(omitted,data)
        score("checked_omission",guarded,truth)
        for p in guarded:
            assert p["status"] in ("identity_conflict","inconsistent_projection")
        t = scans[2]
        cases = {
            "missing_reading": [],
            "ambiguous_mark": [replace(t,mark=tags[1])],
            "shared_receipt": [replace(t,receipt=reports[0].receipt)],
            "changed_inventory": [replace(t,mark="alien")],
            "conflicting_readings": [t,replace(t,mark="other")],
        }
        for reason, values in cases.items():
            result = run(reports,{**data,c.source:values})
            assert all(p["status"] == reason for p in result)
            if not values:
                assert result[0]["requested"] == [("garage",2,c.source,"reader")]
            score("invalid_sensor",result,truth)
        for field,value in (("source",a.source),("sequence",3),("scope","other"),("origin","desk")):
            result = run(reports,{**data,c.source:[replace(t,**{field:value})]})
            assert all(p["status"] == "unbound_reading" for p in result)
            score("invalid_sensor",result,truth)
        swapped = {**data,c.source:[replace(t,mark=tags[1])],
                   d.source:[replace(scans[3],mark=tags[0])]}
        score("sensor_and_reports_wrong",run(omitted,swapped),truth)
        score("sensor_wrong_only",run(reports,swapped),truth)
    assert scores == {
        "valid":{"correct":10}, "stable":{"correct":6,"withheld":2},
        "original_omission":{"wrong":6,"withheld":4}, "checked_omission":{"withheld":10},
        "invalid_sensor":{"withheld":90}, "sensor_wrong_only":{"withheld":10},
        "sensor_and_reports_wrong":{"wrong":6,"withheld":4}}
    return scores


if __name__ == "__main__":
    print(audit())
