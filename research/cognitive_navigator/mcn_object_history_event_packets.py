"""Offline replay. Restrict text to user sentences containing a candidate phrase."""
import hashlib
import json
from pathlib import Path
import sys
from .mcn_package_trail import tokens
from .mcn_amount_binding import DATA


def clauses(body, phrase):
    seq = list(tokens(body))
    left = 0
    for i, (w, _, end) in enumerate(seq):
        if w in (".","!","?",";") or i == len(seq)-1:
            part = [t[0] for t in seq[left:i+1]]
            if any(" ".join(p)==phrase for p in zip(part,part[1:])):
                yield [seq[left][1],end,body[seq[left][1]:end]]
            left = i+1


def run(source, trails, out):
    with source.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest() != DATA:
            raise ValueError("invalid source")
    data = {e["question_id"]:e for e in json.loads(source.read_bytes())}
    packets = {}
    rows = json.loads(trails.read_bytes())
    for r in rows:
        qid = r["id"]
        if qid in packets:
            continue
        e = data[qid]
        pairs = [hit for row in rows if row["id"] == qid for hit in row["hits"]]
        turns = [(s,t) for s,session in enumerate(e["haystack_sessions"]) for t in session]
        fragments = []
        for j,p in sorted({(j,p) for a,b,p in pairs for j in (a,b)}):
            s,t = turns[j]
            if t["role"] != "user":
                raise ValueError("wrong speaker")
            fragments.append([j,p,s,e["haystack_dates"][s],list(clauses(t["content"],p))])
        packets[qid] = dict(question=e["question"],as_of=e["question_date"],fragments=fragments)
    out.write_text(json.dumps(packets,sort_keys=True))


if __name__ == "__main__":
    run(*map(Path,sys.argv[1:]))
