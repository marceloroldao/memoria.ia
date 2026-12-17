"""Experimental recurrence learner: user-only, session-local, append-only witnesses."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import mcn_reference_memory as v1

SNAPSHOT = Path(__file__).with_name("mcn_reference_v2.json")
# Synthetic episodes: declared inventory name, two user observations. No expected alias field.
EPISODES = (
    ("porcelain plates","I packed porcelain plates.","These plates are delicate."),
    ("wool gloves","I bought wool gloves.","These gloves are warm."),
    ("bamboo poles","I found bamboo poles.","These poles are long."),
    ("silk dresses","I washed silk dresses.","My dresses are dry."),
    ("wooden bowls","I made wooden bowls.","My bowls are small."),
    ("cotton shirts","I chose cotton shirts.","My shirts are blue."),
    ("livros raros","Comprei livros raros.","Esses livros são caros."),
    ("barcos novos","Vi barcos novos.","Esses barcos são rápidos."),
    ("pratos fundos","Lavei pratos fundos.","Esses pratos são azuis."),
    ("tecidos finos","Escolhi tecidos finos.","Aqueles tecidos são leves."),
    ("brincos dourados","Achei brincos dourados.","Aqueles brincos são meus."),
    ("trilhos antigos","Encontrei trilhos antigos.","Aqueles trilhos são curtos."),
    ("botas altas","Guardei botas altas.","Minhas botas são novas."),
    ("luvas vermelhas","Comprei luvas vermelhas.","Minhas luvas são confortáveis."),
    ("bolsas pequenas","Organizei bolsas pequenas.","Minhas bolsas são leves."),
)


def digest(obj):
    return sha256(v1.encode(obj).encode()).hexdigest()


def start():
    return {"version":2,"parent":digest(v1.restore()),"evidence":{}}


def observe(state,labels,rows):
    """Learn a marker plus one boundary token from a single inventory name."""
    if len(labels)!=1:
        return False
    name = v1.words(labels[0])
    if len(name)<2 or name[0]==name[-1]:
        return False
    previous = {}
    for session,j,role,text in sorted(rows):
        if role!="user":
            continue
        w = v1.words(text)
        old = previous.get(session)
        previous[session] = (j,w)
        if old is None or old[0]>=j or len(w)<3 or w[2] not in ("is","are","são"):
            continue
        if not w[0].isalpha() or w[0] in name or w[1] not in (name[0],name[-1]):
            continue
        if not any(old[1][i:i+len(name)]==name for i in range(len(old[1]))):
            continue
        marker,head = w[:2]
        side = "left" if head==name[0] else "right"
        key = digest([marker,side,head])
        record = dict(marker=marker,side=side,head_hash=digest(head),pair_hash=digest([old[1],w]))
        # One vote per distinct copied word. Rewording the rest cannot amplify it.
        if key not in state["evidence"]:
            state["evidence"][key]=record
            return True
    return False


def materialize(state):
    base = v1.restore()
    if state["version"]!=2 or state["parent"]!=digest(base):
        raise ValueError("wrong parent")
    votes = defaultdict(lambda:defaultdict(set))
    for e in state["evidence"].values():
        votes[e["marker"]][e["side"]].add(e["head_hash"])
    rules = list(base["rules"])
    for marker,sides in sorted(votes.items()):
        if len(sides)!=1 or any(r["marker"]==marker for r in base["rules"]):
            continue
        side,hits = next(iter(sides.items()))
        if len(hits)>=3:
            rules.append(dict(marker=marker,side=side,width=1,support=len(hits)))
    return {"rules":rules}


def episode(i,example):
    label,first,second = example
    return [label],[(i,1,"user",first),(i,2,"user",second)]


def train():
    s = start()
    for i,e in enumerate(EPISODES):
        observe(s,*episode(i,e))
    return s


def checkpoint(s):
    return v1.encode(dict(state=s,checksum=digest(s),policy=materialize(s)))


def load(raw):
    s = json.loads(raw)["state"]
    if raw!=checkpoint(s):
        raise ValueError("invalid checkpoint")
    return s


def restore():
    s = load(SNAPSHOT.read_text())
    if s!=train():
        raise ValueError("unexpected witnesses")
    return materialize(s)


def test():
    from .reference_transfer_probe import NOVEL
    policy = restore()
    assert policy["rules"][:5]==v1.restore()["rules"]
    assert len(policy["rules"])==10
    s = start()
    for i,e in enumerate(EPISODES):
        labels,rows = episode(i,e)
        assert observe(s,labels,rows)
        assert not observe(s,labels,rows)
        s = load(checkpoint(s))
        assert len(materialize(s)["rules"])==5+(i+1)//3
    assert checkpoint(s)==SNAPSHOT.read_text()
    assert not observe(s,["glass plates"],[(1,1,"user","glass plates"),(1,2,"user","These plates are shiny.")])
    assert not observe(s,["glass spoons"],[(1,1,"user","glass spoons"),(2,2,"user","These spoons are shiny.")])
    assert not observe(s,["glass spoons"],[(1,1,"user","glass spoons"),(1,2,"assistant","These spoons are shiny.")])
    assert observe(s,["plates green"],[(1,1,"user","plates green"),(1,2,"user","These plates are green.")])
    assert len(materialize(s)["rules"])==9
    try:
        load(checkpoint(s).replace('"support": 3','"support": 99'))
    except ValueError:
        pass
    else:
        raise AssertionError("corruption accepted")
    def score(rules,pairs):
        index = v1.aliases(rules,[name for name,_ in pairs])
        answers = [v1.resolve(index,short) for _,short in pairs]
        assert all(got in (None,name) for got,(name,_) in zip(answers,pairs))
        return sum(x is not None for x in answers)
    assert (score(v1.restore(),NOVEL),score(policy,NOVEL))==(5,10)
    print("PASS: recurrence, cold reload, conflict quarantine, mixed regression 5 -> 10 of 12")


if __name__=="__main__":
    if sys.argv[1:]==["train"]:
        with SNAPSHOT.open("x") as f:
            f.write(checkpoint(train()))
    else:
        test()
