"""Exploratory elapsed-day proposal for one quoted work. No answer replacement."""
import json
import sys
from pathlib import Path
from .event_review import inspect, words


def work(text):
    cleaned = text.replace("“",'"').replace("”",'"').replace("‘","'").replace("’","'")
    mark = '"' if '"' in cleaned else "'"
    parts = cleaned.split(mark)
    if len(parts)!=3:
        return None
    prefix,title,suffix = map(words,parts)
    if not title or len(suffix)<3 or suffix[0]!="by" or not all(t.isalpha() for t in suffix[1:3]):
        return None
    return prefix,title,suffix[1:3],suffix[3:]


def interval(packet,hits):
    q = work(packet["question"])
    if not q or q[0] != ("how","many","days","did","it","take","me","to","finish") or q[3]!=("?",):
        return None
    phrase = " ".join(q[2])
    pairs = {(a,b) for a,b,p in hits if p==phrase}
    selected = {j for pair in pairs for j in pair}
    facts = {}
    for f in packet["fragments"]:
        j,p,s,reported,spans = f
        if j not in selected or p!=phrase:
            continue
        status, frame = inspect(f,packet["question"],packet["as_of"])
        if status!="candidate" or frame[1] is None:
            return None
        body = spans[0][2]
        obj = work(body)
        if not obj or obj[1:3]!=q[1:3] or frame[0] not in ("start","finish"):
            return None
        if frame[0] in facts or set(words(body)) & {"again","rereading","reread","twice","another","second"}:
            return None
        verb = {"start":"started","finish":"finished"}[frame[0]]
        if verb not in obj[0]:
            return None
        gap = obj[0][obj[0].index(verb)+1:]
        if gap and gap[-1]==",":
            gap = gap[:-1]
        if gap not in ((),("reading",)):
            if not (2<=len(gap)<=5 and gap[0] in ("a","an","the","my")
                    and gap[-1] in ("book","novel","memoir","biography","audiobook")
                    and all(w.isalpha() and w not in {"of","on","about","by","and","or","for"}
                            for w in gap[1:-1])):
                return None
        if obj[3][:1] not in (("today",),("yesterday",)) and obj[3][:2] not in (
                (",","today"),(",","yesterday")):
            return None
        facts[frame[0]] = (frame[1],j,s)
    if set(facts)!={"start","finish"}:
        return None
    a,i,s = facts["start"]
    b,j,t = facts["finish"]
    if a>=b or s==t or (i,j) not in pairs:
        return None
    return dict(start=str(a),end=str(b),days=(b-a).days,turns=[i,j],automatic_admission=False)


def test():
    q = "How many days did it take me to finish 'Glass River' by Ana Silva?"
    def fragment(j,s,d,text):
        return [j,"ana silva",s,d,[[0,len(text),text]]]
    first = fragment(1,1,"2024/02/28",'I started reading "Glass River" by Ana Silva today.')
    end = 'I finished "Glass River" by Ana Silva today.'
    def check(text=end,d="2024/03/01",s=2,extra=(),question=q):
        packet = dict(question=question,as_of="2024/04/01",
                      fragments=[first,fragment(2,s,d,text),*extra])
        return interval(packet,[(1,2,"ana silva"),(1,3,"ana silva")] if extra else [(1,2,"ana silva")])
    assert check()["days"]==2 and check(end.replace("today","yesterday"))["days"]==1
    for a,b in (("River","Lake"),("Silva","Santos"),("today","recently"),("I ","She "),
                ("I ","I never "),("today","again today"),("finished","started"),
                ("finished","finished a review of"),("finished","finished a review of the book")):
        assert check(end.replace(a,b)) is None
    assert not check(s=1) and not check(d="2024/02/01") and not check(d="2025/01/01")
    assert not check(extra=[fragment(3,3,"2024/03/02",end)])
    assert not check(question=q.replace("days","months"))


if __name__=="__main__":
    test()
    if len(sys.argv)>1:
        packets,rows = [json.loads(Path(p).read_text()) for p in sys.argv[1:3]]
        for r in rows:
            result = interval(packets[r["id"]],r["hits"])
            if result:
                print(r["id"],r["arm"],result)
