"""Count explicit pause vocabulary across user turns. No answer labels or text export."""
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import sys
from .mcn_amount_binding import DATA
from .mcn_reference_memory import words

PAUSE = {"paused","interrupted","stopped"}
RESUME = {"resumed","restarted"}
MARKERS = PAUSE | RESUME | {"continued"}


def measure(sessions):
    seen, counts = set(), Counter()
    pauses, resumptions = set(), set()
    for i,session in enumerate(sessions):
        for turn in session:
            if turn["role"]!="user":
                continue
            seq = words(turn["content"])
            if seq in seen:
                continue
            seen.add(seq)
            hits = MARKERS.intersection(seq)
            if hits:
                counts["turns"]+=1
                counts.update(hits)
            if hits & PAUSE:
                pauses.add(i)
            if hits & RESUME:
                resumptions.add(i)
    counts["pause_then_resume"] = int(any(a<b for a in pauses for b in resumptions))
    return counts


def run(source,packets,out):
    with source.open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=DATA:
            raise ValueError("invalid source")
    ids = set(json.loads(packets.read_bytes()))
    rows = {e["question_id"]:measure(e["haystack_sessions"])
            for e in json.loads(source.read_bytes()) if e["question_id"] in ids}
    assert len(rows)==108 and ids==set(rows)
    keys = sorted(MARKERS|{"turns","pause_then_resume"})
    totals = {k:sum(r[k] for r in rows.values()) for k in keys}
    cases = {k:sum(bool(r[k]) for r in rows.values()) for k in keys}
    print("pause vocabulary",totals,cases)
    out.write_text(json.dumps(dict(totals=totals,cases=cases,rows=rows),sort_keys=True))


if __name__=="__main__":
    def line(text,role="user"):
        return [dict(role=role,content=text)]
    assert not measure([line("I paused."),line("I resumed.","assistant")])["pause_then_resume"]
    assert not measure([line("I resumed."),line("I stopped.")])["pause_then_resume"]
    assert measure([line("I paused."),line("I restarted.")])["pause_then_resume"]
    if len(sys.argv)>1:
        run(*map(Path,sys.argv[1:]))
