"""Test against day-by-day occupancy, independent of interval arithmetic."""
from datetime import date,timedelta
from itertools import product
from dataclasses import replace
from random import Random
from .episode_clock import Event,replay,replay_lines


def test():
    rng = Random(733)
    base = date(2024,2,26)
    end = date(2024,4,1)
    key = ("lab","Ana","Órbita","first")
    def event(i,action):
        d = base+timedelta(days=i)
        return Event(str(i),*key,action,d,d)
    count = 0
    for n in range(2,13):
        for inner in product((0,1),repeat=n-2):
            days = (1,*inner,1)
            rows = [event(0,"start")]
            for i in range(1,n):
                if days[i]!=days[i-1]:
                    rows.append(event(i,"resume" if days[i] else "pause"))
                elif days[i]:
                    rows.append(event(i,"continue"))
            rows.append(event(n,"finish"))
            rng.shuffle(rows)
            result = replay(rows+[rows[0]],key,end,complete=True)
            assert result["status"]=="proposal" and not result["automatic_admission"]
            assert (result["elapsed_days"],result["running_days"],result["paused_days"]) == (
                len(days),sum(days),days.count(0))
            assert result == replay(reversed(rows),key,end,complete=True)
            assert replay(rows,key,end)["running_days"] is None
            count += 1
    assert count==2047
    a,b,c,d = event(0,"start"),event(2,"pause"),event(5,"resume"),event(9,"finish")
    bad = [[a,c,d],[a,b,d],[b,c,d],[a,b,c],[a,b,c,d,event(10,"start")],
           [a,b,replace(c,happened=b.happened),d],[a,replace(d,reported=base)],
           [a,replace(d,source=a.source)],[a,replace(d,action="unknown")],
           [a,replace(d,reported=end+timedelta(days=1))]]
    for field in ("actor","activity","episode","scope"):
        bad.append([a,replace(d,**{field:"other"})])
    for rows in bad:
        assert "elapsed_days" not in replay(rows,key,end,complete=True)
    delayed = replace(b,reported=end)
    assert replay([a,delayed,c,d],key,end,complete=True)["paused_days"]==3
    other = [replace(e,episode="second",source="other"+e.source) for e in (a,d)]
    both = [a,b,c,d]+other
    assert replay(both,key,end,complete=True)["running_days"]==6
    assert replay(both,other[0].key,end,complete=True)["running_days"]==9
    assert replay([a,d],key,end)["running_days"] is None
    assert replay([a,d],key,end,complete=True)["running_days"]==9  # false coverage claim
    examples = 0
    for name in ("Circuito Norte","Pomar","Open Water","Caderno Azul"):
        target = (key[0],key[1],name,key[3])
        for who,verbs,when in (("Eu","iniciei continuei pausei retomei terminei","ontem"),
                               ("I","started continued paused resumed finished","yesterday")):
            lines = [(str(i),base+timedelta(days=i+1),f'{who} {v} "{name}" {when}.')
                     for i,v in zip((0,1,2,5,9),verbs.split(),strict=True)]
            out = replay_lines(lines,target,end,complete=True)
            assert (out["elapsed_days"],out["running_days"],out["paused_days"])==(9,6,3)
            assert replay_lines(lines+[("x",base,"Maybe I stopped.")],target,end)["status"]=="unparsed"
            examples += 1
    print(count,"occupancy patterns,",len(bad),"blocked sequences,",examples,"controlled narratives")


if __name__=="__main__":
    test()
