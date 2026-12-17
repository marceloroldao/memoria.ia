"""Offline shadow triage of verified V3 packets. Never resolves ownership."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import zipfile
from .mcn_reference_memory import words

DIGEST = "e8e7a36e471bfba99f8b25f077aa9925c3ff76e79ab53346179f119e0c3093c0"


def triage(packet):
    m = packet["mention"]
    if packet["repeated_message"]:
        return "duplicate"
    marker = words(m["phrase"])[0]
    anchors = [a for a in packet["anchors"] if a["first_copy"]==a["span"][0]]
    if marker!="my" or not anchors:
        return "insufficient"
    if any(words(a["phrase"])[0] in {"your","their","his","her","our"} for a in anchors):
        return "role_shift"
    if len(anchors)!=1:
        return "multiple_spans"
    source = anchors[0]
    if source["span"][0]>=m["span"][0]:
        return "insufficient"
    before = words(source["before"])
    after = words(source["after"])
    if not before or before[-1] not in {"a","an"}:
        return "insufficient"
    if after[:2]==("that","i"):
        after = after[1:]
    if after[:2]==("i","just"):
        after = after[:1]+after[2:]
    if len(after)<3 or after[0]!="i" or after[1] not in {"bought","purchased"} or after[2] not in {".","!"}:
        return "insufficient"
    veto = {"not","never","if","could","would","might","pretend","another","returned",
            "sold","gift","imagine","suppose","didn't","other","lost","replaced"}
    if veto.intersection(before+after+words(m["before"])+words(m["after"])):
        return "insufficient"
    return "purchase_hypothesis"


def test():
    from .mcn_identity_probe import inspect_frames
    from .mcn_reference_composition import coverage,restore
    policy = restore()
    for label in ("studio microphone","optical meter","electric guitar","travel backpack"):
        def check(first,second=None):
            rows = [(1,1,"user",first),(1,2,"user",second or f"My {label} is here.")]
            packets = inspect_frames(rows,coverage(policy,rows))
            return [triage(x) for x in packets]
        first = f"I have a red {label} that I bought."
        assert check(first)==["purchase_hypothesis"]
        assert check(first,first+" My "+label+" is here.")==["multiple_spans"]
        assert check(f"Use your {label}.")==["role_shift"]
        for prior in (f"A red {label} I never bought.",f"A red {label} I bought for someone.",
                      f"I saw a red {label}.",f"I sold a red {label} I purchased."):
            assert "purchase_hypothesis" not in check(prior)
        assert check(first,f"My {label} is here. I sold it.")==["insufficient"]
    print("PASS: 4 synthetic proposals and 28 veto checks")


def run(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("wrong blind packet archive")
    with zipfile.ZipFile(path) as z:
        rows = json.loads(z.read("blind.json"))
    if len({(r["arm"],r["question_id"]) for r in rows})!=216:
        raise ValueError("incomplete run")
    for arm in ("dense14","rare_capped"):
        events = [(r["question_id"],p) for r in rows if r["arm"]==arm for p in r["identity_review"]]
        print(arm,dict(Counter(triage(p) for _,p in events)))
        print([(q,p["anchors"][0]["span"],p["mention"]["span"]) for q,p in events
               if triage(p)=="purchase_hypothesis"])


if __name__=="__main__":
    test()
    if len(sys.argv)==2:
        run(Path(sys.argv[1]))
