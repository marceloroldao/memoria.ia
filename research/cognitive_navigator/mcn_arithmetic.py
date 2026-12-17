"""Experimental procedure memory. Neither model output nor training data writes to MCN."""
import hashlib
import json
import re
import sys
from pathlib import Path

SNAPSHOT = Path(__file__).with_name("mcn_arithmetic_v1.json")
OPERATIONS = {"sum":sum, "max":max, "min":min, "range":lambda xs:max(xs)-min(xs)}
MONEY = r"(?<![\w$+\-])\$(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*|0)(?![\w]|[.,]\d)"
AMOUNT = re.compile(MONEY)
CHAIN = re.compile(MONEY + r"(?:\s+\+\s+" + MONEY + r")+")
WORD = re.compile("[a-z]+")


def examples():
    for i,topic in enumerate(("freight","tools","repairs","rent","fuel","books")):
        x = [3+i,11+i,19+i]
        for cue,y in (("total",33+3*i),("combined",33+3*i),("maximum",19+i),
                      ("minimum",3+i),("difference",16)):
            yield (f"Calculate the {cue} for {topic}",x,y)


def train(rows):
    # Count distinct operand sequences only. Retain unambiguous operator associations.
    rows = sorted({(q,tuple(xs),y) for q,xs,y in rows})
    links = {}
    for q,xs,y in rows:
        valid = {k for k,f in OPERATIONS.items() if f(xs)==y}
        for word in set(WORD.findall(q.lower())):
            choices,seen = links.setdefault(word,(set(OPERATIONS),set()))
            choices.intersection_update(valid)
            seen.add(xs)
    cues = {w:dict(op=next(iter(opts)),support=len(seen)) for w,(opts,seen) in links.items()
            if len(opts)==1 and len(seen)>=3}
    return dict(version=1,source="synthetic-v1",examples=len(rows),cues=cues,
                source_sha256=hashlib.sha256(json.dumps(rows).encode()).hexdigest())


def encode(state):
    return json.dumps(state,sort_keys=True,indent=2)+"\n"


def restore(path=SNAPSHOT):
    raw = path.read_text()
    if raw != encode(train(examples())):
        raise ValueError("unexpected learned state")
    return json.loads(raw)


def route(state,question):
    ops = {state["cues"][w]["op"] for w in WORD.findall(question.lower()) if w in state["cues"]}
    return next(iter(ops)) if len(ops)==1 else None


def amounts(text):
    return [int(m.group()[1:].replace(",","")) for m in AMOUNT.finditer(text)]


def audit(state,question,proposal,sources):
    # Shadow check only. Value occurrence does not prove item binding or completeness.
    op = route(state,question)
    if op != "sum":
        return dict(status="no_sum_route",op=op)
    matches = list(CHAIN.finditer(proposal))
    if len(matches)!=1 or proposal.count("+") != matches[0].group().count("+"):
        return dict(status="no_single_chain")
    chain = matches[0]
    xs = amounts(chain.group())
    outside = proposal[:chain.start()]+" "+proposal[chain.end():]
    if len(amounts(outside))!=1 or outside.count("$")!=1:
        return dict(status="ambiguous_claim")
    claim = amounts(outside)[0]
    refs = {}
    for index,role,body in sources:
        if role != "user":
            continue
        for m in AMOUNT.finditer(body):
            value = amounts(m.group())[0]
            if value in xs:
                refs.setdefault(value,[]).append([index,m.start(),m.end()])
    ready = len(set(xs))==len(xs) and all(len(refs.get(x,[]))==1 for x in xs)
    return dict(status="unique_amounts" if ready else "unresolved_sources", operands=xs,
                claimed=claim,computed=OPERATIONS[op](xs),disagreement=claim!=sum(xs),
                user_offsets=refs,automatic_replacement=False)


def test():
    state = restore()
    rows = list(examples())
    assert train(rows+rows[::-1])==state
    assert not train([])["cues"]
    assert not train(rows+[("total",[3,11,19],19)])["cues"].get("total")
    assert route(state,"total or maximum") is None and route(state,"What price?") is None
    for word,op in (("combined","sum"),("total","sum"),("difference","range"),
                    ("minimum","min"),("maximum","max")):
        assert route(state,"What is the "+word+" for hardware?")==op
    q,p = "What is the total for hardware?", "$95 ($12 + $45 + $7)"
    src = [(5,"user","$12 and $45"),(7,"user","$7")]
    out = audit(state,q,p,src)
    assert out["computed"]==64 and out["disagreement"] and out["status"]=="unique_amounts"
    assert audit(state,q,p,src[:1]+[(7,"assistant","$7")])["status"]=="unresolved_sources"
    assert audit(state,q,p,src+src)["status"]=="unresolved_sources"
    assert audit(state,q,"$6 ($3 + $3)",src)["status"]=="unresolved_sources"
    assert audit(state,q,"$8 ($4.50 + $3.50)",src)["status"]=="no_single_chain"
    print("PASS: reload, duplicate, conflict, routing, arithmetic and provenance")


if __name__ == "__main__":
    if sys.argv[1:] == ["train"]:
        with SNAPSHOT.open("x") as f:
            f.write(encode(train(examples())))
    else:
        test()
