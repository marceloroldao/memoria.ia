"""Learn token-copy patterns. A match is a proposed reference, never a purchase."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

from .mcn_package_trail import tokens

SNAPSHOT = Path(__file__).with_name("mcn_reference_v1.json")
# Independent supervised pairs. No benchmark rows, prices, or generated answers.
EXAMPLES = (
    ("brass hinges","the hinges"), ("woven baskets","the baskets"),
    ("blue ceramic mugs","the mugs"), ("cedar planks","the planks"),
    ("purple glass bottles","the glass bottles"), ("white cotton socks","the cotton socks"),
    ("small paper bags","the paper bags"), ("large wool blankets","the wool blankets"),
    ("walnut chairs","those chairs"), ("linen napkins","those napkins"),
    ("black leather boots","those boots"), ("salted crackers","those crackers"),
    ("parafusos curtos","os parafusos"), ("copos azuis","os copos"),
    ("cadernos escolares","os cadernos"), ("cabos de cobre","os cabos"),
    ("tintas claras","as tintas"), ("canetas pretas","as canetas"),
    ("pilhas novas","as pilhas"), ("folhas de papel","as folhas"),
)


def words(text):
    return tuple(w for w,_,_ in tokens(text))


def learn(pairs):
    rows = sorted(set((words(a),words(b)) for a,b in pairs))
    support = defaultdict(set)
    for full,short in rows:
        if len(short)<2 or len(short)>len(full):
            continue
        # Infer contiguous copy spans anchored at either boundary.
        body = short[1:]
        n = len(body)
        sides = [s for s,part in (("left",full[:n]),("right",full[-n:])) if part==body]
        if len(sides)==1:
            support[short[0],sides[0],n].add(full)
    return dict(version=1, examples=len(rows),
                training_sha256=hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
                rules=[dict(marker=k[0],side=k[1],width=k[2],support=len(v))
                       for k,v in sorted(support.items()) if len(v)>=3])


def encode(state):
    return json.dumps(state,sort_keys=True,indent=2)+"\n"


def restore(path=SNAPSHOT):
    saved = path.read_text()
    if saved!=encode(learn(EXAMPLES)):
        raise ValueError("reference snapshot mismatch")
    return json.loads(saved)


def aliases(state,labels):
    index = defaultdict(set)
    for label in labels:
        name = words(label)
        for rule in state["rules"]:
            n = rule["width"]
            if n>=len(name):
                continue
            part = name[:n] if rule["side"]=="left" else name[-n:]
            index[(rule["marker"],*part)].add(label)
    return index


def resolve(index,short):
    options = index.get(words(short),set())
    return next(iter(options)) if len(options)==1 else None


def trace(state,labels,rows):
    """Use only declared names and prior user occurrences in the same session."""
    index = aliases(state,labels)
    full = {words(label):label for label in labels}
    anchors, links = {},[]
    for session,j,role,text in sorted(rows):
        if role!="user":
            continue
        raw = list(tokens(text))
        ws = tuple(t[0] for t in raw)
        for i in range(len(ws)):
            matches = [k for k in full if ws[i:i+len(k)]==k]
            if matches:
                key = max(matches,key=len)
                anchors[session,full[key]] = [j,raw[i][1],raw[i+len(key)-1][2]]
            candidates = [k for k in index if ws[i:i+len(k)]==k]
            if not candidates:
                continue
            key = max(candidates,key=len)
            if any(ws[i+1:i+1+len(k)]==k for k in full):
                continue
            end = i+len(key)
            if end<len(ws) and ws[end].isalnum() and ws[end] not in (
                    "is","are","cost","costs","was","were","custam","custou","são"):
                continue
            choices = sorted(index[key])
            label = choices[0] if len(choices)==1 else None
            anchor = anchors.get((session,label))
            if anchor and anchor[0]==j and anchor[2]>raw[i][1]:
                anchor = None
            status = "ambiguous" if not label else "proposed" if anchor else "no_prior_name"
            links.append(dict(status=status,session=session,choices=choices,anchor=anchor,
                              mention=[j,raw[i][1],raw[end-1][2]]))
    return links


def test():
    state = restore()
    assert learn(EXAMPLES+EXAMPLES[::-1])==state
    assert not learn(EXAMPLES[:2]*5)["rules"]
    # Explicitly specified evaluation pairs with unseen names and copied words.
    holdout = (
        ("amber beads","the beads"),("steel bolts","the bolts"),
        ("green garden hoses","the hoses"),("oak shelves","the shelves"),
        ("extra long cables","the long cables"),("tiny metal boxes","the metal boxes"),
        ("new rubber seals","the rubber seals"),("red plastic clips","the plastic clips"),
        ("cotton towels","those towels"),("spare batteries","those batteries"),
        ("fresh peaches","those peaches"),("wireless sensors","those sensors"),
        ("filtros verdes","os filtros"),("motores industriais","os motores"),
        ("relógios antigos","os relógios"),("fones de ouvido","os fones"),
        ("lâmpadas brancas","as lâmpadas"),("chaves pequenas","as chaves"),
        ("mochilas escolares","as mochilas"),("caixas de madeira","as caixas"))
    labels = [a for a,b in holdout]
    assert not set(labels)&{a for a,b in EXAMPLES}
    assert not {words(b)[1:] for a,b in holdout}&{words(b)[1:] for a,b in EXAMPLES}
    old = {"rules":[dict(marker="the",side="right",width=1)]}
    scores = {}
    for key,policy in (("empty",learn([])),("old",old),("trained",state)):
        index = aliases(policy,labels)
        scores[key] = sum(resolve(index,b)==a for a,b in holdout)
    assert scores==dict(empty=0,old=4,trained=20)
    for label,short in holdout:
        a,b = (0,1,"user",label+"."),(0,2,"user",short+".")
        links = trace(state,labels,[b,a])
        assert len(links)==1 and links[0]["status"]=="proposed" and links[0]["choices"]==[label]
        assert trace(state,labels,[a,(1,2,"user",short+".")])[0]["status"]=="no_prior_name"
        assert trace(state,labels,[(0,3,"user",label+"."),b])[0]["status"]=="no_prior_name"
        assert trace(state,labels,[(0,1,"assistant",label+"."),b])[0]["status"]=="no_prior_name"
        assert not trace(state,labels,[a,(0,2,"assistant",short+".")])
        body = short.split(" ",1)[1]
        competitor = body+" extra" if label.startswith(body+" ") else "alternate "+body
        assert trace(state,[label,competitor],[a,b])[0]["status"]=="ambiguous"
    print("PASS: synthetic reference tests",scores)


if __name__=="__main__":
    if sys.argv[1:]==["train"]:
        with SNAPSHOT.open("x") as f:
            f.write(encode(learn(EXAMPLES)))
    else:
        test()
