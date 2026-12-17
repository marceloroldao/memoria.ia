"""Cost of a batch veto when the reporters jointly omit one two-field exchange."""
from collections import Counter
from random import Random
from .transfer_scale_probe import swaps
from .mcn_object_history_continuity import Observation
from .mcn_object_history_transfer import Report, Exchange, reconcile
from .continuity_witness import Reading, verify


def test():
    rng = Random(919)
    scores = Counter()
    origins = ("desk", "shop")
    for plan in swaps(range(4)):
        for missing in plan:
            tags = [str(rng.getrandbits(80)) for _ in range(4)]
            rows, scans, truth, prior = [], {}, {}, []
            owners = list(range(4))
            for i,j in plan:
                owners[i],owners[j] = owners[j],owners[i]
            for seq in (1,2):
                for i,tag in enumerate(tags):
                    source = str(rng.getrandbits(96))
                    j = i if seq == 1 else owners[i]
                    rows.append(Observation(source,"garage",seq,"car","Kombi",f"f{j}",f"k{j}","blue"))
                    scans[source] = [Reading("garage",seq,source,"reader","scan-"+source,tag)]
                    if seq == 1:
                        prior.append(source)
                    else:
                        truth[source] = prior[i]
            rng.shuffle(rows)
            def reports(pairs):
                events = tuple(Exchange(field,prior[i],prior[j]) for i,j in pairs
                               for field in ("keeper","feature"))
                return [Report("garage",1,2,o,"receipt-"+o,True,events) for o in origins]
            def evaluate(batch, isolate=False):
                return verify(rows,batch,"garage",1,2,origins,"reader",lambda s,t,h,o: scans[h], isolate=isolate)
            incomplete = reports([pair for pair in plan if pair != missing])
            baseline = reconcile(rows,incomplete,"garage",1,2,origins)
            for p in baseline:
                scores["correct" if p["prior"] == truth[p["observation"]] else "wrong"] += 1
            for p in evaluate(incomplete):
                assert p["status"] == "identity_conflict" and "prior" not in p
                scores["withheld"] += 1
            for p in evaluate(incomplete, True):
                if p["status"] == "identity_conflict":
                    assert "prior" not in p
                    scores["isolated_withheld"] += 1
                else:
                    assert p["prior"] == truth[p["observation"]]
                    scores["isolated_correct"] += 1
            for p in evaluate(reports(plan)):
                assert p["prior"] == truth[p["observation"]]
                scores["after_repair"] += 1
    assert scores == dict(correct=24,wrong=24,withheld=48,after_repair=48,isolated_correct=24,isolated_withheld=24)
    print(scores)


if __name__ == "__main__":
    test()
