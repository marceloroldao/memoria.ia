"""Paired omission experiment and regression replay of frozen LongMemEval packets."""
from collections import Counter
from datetime import date,timedelta
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys
import zipfile
from .episode_clock import Event,replay
from .event_interval import interval,work
from .event_review import stamp,words


def omissions():
    start = date(2024,1,1)
    key = ("study","speaker","trial","one")
    totals = Counter()
    for left,right in combinations(range(1,10),2):
        def e(i,action):
            day = start+timedelta(days=i)
            return Event(str(i),*key,action,day,day)
        a,b,c,d = e(0,"start"),e(left,"pause"),e(right,"resume"),e(10,"finish")
        expected = 10-(right-left)
        for label,rows in (("intact",[a,b,c,d]),("missing_pause",[a,c,d]),
                           ("missing_resume",[a,b,d]),("missing_both",[a,d])):
            for complete in (True,False):
                out = replay(rows,key,d.reported,complete=complete)
                if "elapsed_days" in out:
                    assert out["elapsed_days"]==10
                value = out.get("running_days")
                outcome = "withheld" if value is None else "correct" if value==expected else "wrong"
                totals[label,complete,outcome]+=1
    assert totals["intact",True,"correct"]==36
    assert totals["missing_both",True,"wrong"]==36
    assert totals["missing_both",False,"withheld"]==36
    assert all(totals[label,True,"withheld"]==36 for label in ("missing_pause","missing_resume"))
    assert not any(not complete and outcome!="withheld" for _,complete,outcome in totals)
    print("omissions",sorted(totals.items()))


def audit(path):
    if sha256(path.read_bytes()).hexdigest()!="d5eb6b4ced3678d4e9404b9759e679857285618a2e59cd90a6f58ddc116f7234":
        raise ValueError("unexpected replay artifact")
    with zipfile.ZipFile(path) as z:
        packets,rows = (json.loads(z.read(name+".json")) for name in ("events","trails"))
    assert len(packets)==108 and len(rows)==324
    markers = {"paused","resumed","continued","interrupted","restarted","stopped"}
    spans = {(qid,j,a,b):text for qid,p in packets.items() for j,_,_,_,parts in p["fragments"]
             for a,b,text in parts}
    print("unique spans",len(spans),"with marker",sum(bool(markers.intersection(words(text)))
                                                       for text in spans.values()))
    proposals = Counter()
    for row in rows:
        packet = packets[row["id"]]
        candidate = interval(packet,row["hits"])
        if not candidate:
            continue
        # This is a consistency check on the old adapter, not fresh extraction.
        _,title,author,_ = work(packet["question"])
        key = (row["id"],"speaker"," ".join(title)," ".join(author))
        dates = {j:stamp(reported) for j,_,_,reported,_ in packet["fragments"]}
        events = [Event(str(j),*key,action,date.fromisoformat(candidate[field]),dates[j])
                  for j,action,field in zip(candidate["turns"],("start","finish"),("start","end"),strict=True)]
        out = replay(events,key,stamp(packet["as_of"]))
        assert out["elapsed_days"]==candidate["days"] and out["running_days"] is None
        proposals[row["arm"]]+=1
        print(row["id"],row["arm"],out)
    print("proposals",proposals)


if __name__=="__main__":
    omissions()
    if len(sys.argv)>1:
        audit(Path(sys.argv[1]))
