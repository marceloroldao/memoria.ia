"""Independent scenario generator for exhaustive disjoint exchanges among four vehicles."""
from itertools import product
from random import Random
from collections import Counter

from .mcn_object_history_transfer import Report, Exchange, reconcile
from .mcn_object_history_continuity import Observation


def swaps(ids):
    if not ids:
        yield ()
        return
    a,*rest=ids
    yield from swaps(rest)
    for b in rest:
        for tail in swaps([x for x in rest if x!=b]):
            yield ((a,b),)+tail


def test():
    rng=Random(8374)
    plans=list(swaps(range(4)))
    assert len(plans)==len(set(plans))==10
    totals=Counter()
    for features,keepers in product(plans,repeat=2):
        pre=[Observation(str(rng.getrandbits(96)),"scope",10,"car","Kombi",f"f{i}",f"k{i}","verde") for i in range(4)]
        actual=[[r.feature,r.keeper] for r in pre]
        events=[]
        for col,exchanges in enumerate((features,keepers)):
            for i,j in exchanges:
                actual[i][col],actual[j][col]=actual[j][col],actual[i][col]
                events.append(Exchange(("feature","keeper")[col],pre[i].source,pre[j].source))
        reports=[Report("scope",10,20,o,"proof-"+o,True,tuple(events)) for o in ("one","two")]
        post=[Observation(str(rng.getrandbits(96)),"scope",20,"car","Kombi",f,k,"preto") for f,k in actual]
        truth={b.source:a.source for a,b in zip(pre,post)}
        rows=pre+post
        rng.shuffle(rows)
        decisions=reconcile(rows,reports,"scope",10,20,{"one","two"})
        assert len(decisions)==4
        for d in decisions:
            totals["correct" if truth[d["observation"]]==d.get("prior") else "other"]+=1
    assert totals=={"correct":400}
    print("PASS: 100 four-car scenarios, 400 proposals with complete simulated reports")


if __name__=="__main__":
    test()
