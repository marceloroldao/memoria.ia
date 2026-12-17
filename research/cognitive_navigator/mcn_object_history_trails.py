"""Exploratory cross-session lexical witnesses. Selection cannot see labels."""
import hashlib
import json
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .mcn_amount_binding import DATA, QA
from .mcn_reference_memory import words

STOP = set("""are was were what how many much which when did does have had has been
will can could would should about there their they them that this these those the and
but for from with you your our into since last first most time more than all both
any some just also like total number get got want know think still before after
during between over past recent recently other new different""".split())


def terms(seq):
    return {w for w in seq if w.isalpha() and len(w) >= 3 and w not in STOP}


def index(rows):
    seen, postings = set(), defaultdict(list)
    for j, session, role, body in sorted(rows):
        if role != "user":
            continue
        seq = words(body)
        signature = tuple(w for w in seq if w.isalnum())
        if signature in seen:
            continue
        seen.add(signature)
        vocab = terms(seq)
        for pair in sorted(set(zip(seq, seq[1:]))):
            if pair[0] != pair[1] and set(pair) <= vocab:
                postings[pair].append((session, j, vocab))
    return postings


def search(postings, question):
    query = terms(words(question))
    for pair, hits in sorted(postings.items()):
        if not query.intersection(pair):
            continue
        for i, (s, a, left) in enumerate(hits):
            for t, b, right in hits[i+1:]:
                if s != t and (left-right)-query and (right-left)-query:
                    yield a, b, " ".join(pair)


def test():
    rows = [(0,0,"user","My blue bicycle needs tires."),
            (1,1,"assistant","My blue bicycle needs brakes."),
            (2,1,"user","MY BLUE BICYCLE NEEDS TIRES!"),
            (3,0,"user","Blue bicycle repair."),
            (4,2,"user","I sold my blue bicycle yesterday.")]
    assert list(search(index(rows[:4]),"Which bicycle?")) == []
    assert list(search(index(rows),"Which bicycle?")) == [(0,4,"blue bicycle"),(3,4,"blue bicycle")]
    assert not list(search(index(rows),"Which car?"))


def run(source, qa, out):
    for path, digest in ((source,DATA),(qa,QA)):
        with path.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest() != digest:
                raise ValueError("input changed")
    data = {e["question_id"]:e for e in json.loads(source.read_bytes())}
    with zipfile.ZipFile(qa) as z:
        cases = [json.loads(z.read(f"case-{i:02d}.json")) for i in range(108)]
    questions = [data[c["question_id"]]["question"] for c in cases]
    results = []
    for i, case in enumerate(cases):
        qid = case["question_id"]
        turns = [(s,t) for s,session in enumerate(data[qid]["haystack_sessions"]) for t in session]
        rows = [(j,s,t["role"],t["content"]) for j,(s,t) in enumerate(turns)]
        choices = {"full":rows}
        for arm in ("dense14","rare_capped"):
            choices[arm] = [rows[j] for j in case["arms"][arm]["indices"]]
        for arm, selected in choices.items():
            postings = index(selected)
            matches = list(search(postings, questions[i]))
            control = list(search(postings, questions[(i+1)%len(cases)]))
            # Labels enter only after search. Two annotated turns need not identify one object.
            def annotated(a,b,pair):
                return all(turns[j][1].get("has_answer") is True for j in (a,b))
            results.append(dict(id=qid,arm=arm,abs=case["is_abstention"],hits=matches,
                                annotated=[m for m in matches if annotated(*m)],control=len(control)))
    out.write_text(json.dumps(results,sort_keys=True))
    print("trail counts",Counter((r["arm"],key) for r in results
                                 for key in ("hits","annotated","control") if r[key]))


if __name__ == "__main__":
    test()
    if len(sys.argv)>1:
        run(*map(Path,sys.argv[1:]))
