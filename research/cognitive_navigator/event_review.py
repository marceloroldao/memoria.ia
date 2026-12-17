"""Read-only event triage. Never merge on shared subject, phrase or time alone."""
from datetime import date, timedelta
from calendar import month_name
from collections import Counter
from pathlib import Path
import json
import sys
from .mcn_reference_memory import words

ACTIONS = {"visited":"visit","attended":"attend","went":"go","bought":"buy",
           "purchased":"buy","met":"meet","finished":"finish","completed":"finish",
           "started":"start","watched":"watch","saw":"see","participated":"participate",
           "joined":"join","traveled":"travel","took":"take","read":"read","sold":"sell"}
BLOCK = set("not never didn't don't won't if might would could should maybe plan planning hope wish want".split())
MONTHS = {name.lower():i for i,name in enumerate(month_name) if i}
N = dict(zip("one two three four five six seven eight nine ten".split(),range(1,11)))


def stamp(text):
    return date.fromisoformat(text[:10].replace("/","-"))


def day(seq, reported):
    found = set()
    for i,w in enumerate(seq):
        if w in ("yesterday","today"):
            found.add(reported-timedelta(days=int(w=="yesterday")))
        if w=="ago" and i>=2 and seq[i-1] in ("days","day","weeks","week"):
            n = seq[i-2]
            count = N.get(n, int(n) if n.isascii() and n.isdigit() and len(n)<4 else None)
            if count is not None:
                found.add(reported-timedelta(days=count*(7 if seq[i-1].startswith("week") else 1)))
        if w in MONTHS and i+1<len(seq):
            d = seq[i+1].removesuffix("st").removesuffix("nd").removesuffix("rd").removesuffix("th")
            j = i+2 + int(seq[i+2:i+3]==(",",))
            if d.isdigit() and j<len(seq) and seq[j].isdigit() and len(seq[j])==4:
                try:
                    found.add(date(int(seq[j]),MONTHS[w],int(d)))
                except ValueError:
                    return None
    return next(iter(found)) if len(found)==1 and max(found)<=reported else None


def companion(seq):
    if "with" in seq:
        tail = seq[seq.index("with")+1:]
        while tail and tail[0] in ("a","an","my","our","the","best","close","good"):
            tail = tail[1:]
        if tail and tail[0].isalpha():
            return tail[0]
    return None


def inspect(fragment, question, as_of):
    j,phrase,session,reported,spans = fragment
    if len(spans)!=1 or stamp(reported)>stamp(as_of):
        return "uncertain",None
    seq = words(spans[0][2])
    if BLOCK.intersection(seq) or "?" in seq:
        return "uncertain",None
    positions = [i for i,w in enumerate(seq) if w in ACTIONS]
    if len(positions)!=1:
        return "action",None
    i = positions[0]
    subject = i-1
    while subject >= 0 and seq[subject] in ("recently","just","also","last","finally","actually"):
        subject -= 1
    if subject < 0 or seq[subject]!="i" or not any(
            seq[k:k+2]==tuple(phrase.split()) for k in range(i+1,len(seq)-1)):
        return "actor_or_order",None
    required = companion(words(question))
    if required and companion(seq[i+1:]) != required:
        return "companion",None
    when = day(seq,stamp(reported))
    return "candidate",(ACTIONS[seq[i]],when)


def decision(left,right):
    if left[0]!="candidate" or right[0]!="candidate":
        return "missing_role_or_action"
    (a,d),(b,e) = left[1],right[1]
    if a!=b:
        return "different_predicates"
    if d is None or e is None:
        return "undated"
    return "different_days" if d!=e else "review_only"


def test():
    def check(sentence, reported="2024/07/04"):
        return inspect([1,"art gallery",1,reported,[[0,len(sentence),sentence]]],
                       "When did I visit an art gallery with a friend?","2024/07/10")
    a = check("I visited the art gallery with a friend yesterday.")
    b = check("I visited the art gallery with my friend two days ago.","2024/07/05")
    assert decision(a,b)=="review_only"
    assert decision(a,check("I visited the art gallery with a friend on July 2, 2024."))=="different_days"
    assert decision(a,check("I visited the art gallery with a friend."))=="undated"
    for s in ("I think she visited the art gallery with a friend.", "She visited the art gallery with a friend.", "I visited the art gallery alone.",
              "I never visited the art gallery with a friend.", "I visited the art gallery with my sister."):
        assert decision(a,check(s))=="missing_role_or_action"
    assert decision(a,check("I visited the art gallery with a friend yesterday.","2024/08/01"))=="missing_role_or_action"


def audit(packets, rows):
    result = []
    for r in rows:
        p = packets[r["id"]]
        frames = {(f[0],f[1]):inspect(f,p["question"],p["as_of"]) for f in p["fragments"]}
        for a,b,label in r["hits"]:
            x,y = frames[a,label],frames[b,label]
            result.append(dict(id=r["id"],arm=r["arm"],hit=[a,b,label],left=x,right=y,
                               status=decision(x,y),annotated=[a,b,label] in r["annotated"]))
    return result


if __name__=="__main__":
    test()
    if len(sys.argv)>1:
        result = audit(*(json.loads(Path(p).read_text()) for p in sys.argv[1:3]))
        Path(sys.argv[3]).write_text(json.dumps(result,default=str,sort_keys=True))
        for arm in ("full","dense14","rare_capped"):
            print(arm,Counter(r["status"] for r in result if r["arm"]==arm))
