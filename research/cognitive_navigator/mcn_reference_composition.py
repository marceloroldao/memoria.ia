"""Frozen V2 analogies. Inferred patterns never count as observed examples."""
from collections import defaultdict
from pathlib import Path
import json
import sys

from . import mcn_reference_growth as v2
from . import mcn_reference_memory as v1

SNAPSHOT = Path(__file__).with_name("mcn_reference_v3.json")


def compose(policy):
    # Three observed corners: M/short, D/short and D/long on the same side.
    observed = {(r["marker"],r["side"],r["width"]):r["support"]
                for r in policy["rules"] if r.get("support",0)>=3 and not r.get("inferred")}
    candidates = defaultdict(list)
    for (m,side,n),strength in sorted(observed.items()):
        if n!=1 or any(a==m and b!=side for a,b,_ in observed):
            continue
        for donor,s,width in sorted(observed):
            key = (m,side,width)
            if s!=side or width<=n or key in observed or (donor,s,n) not in observed:
                continue
            candidates[key].append(dict(donor=donor, support_path=[
                strength,observed[donor,s,n],observed[donor,s,width]]))
    return [dict(marker=m,side=s,width=w,support=0,inferred=True,paths=paths)
            for (m,s,w),paths in sorted(candidates.items())]


def build():
    parent = v2.restore()
    return dict(version=3,parent=v2.digest(parent),inferred=compose(parent))


def restore():
    snapshot = json.loads(SNAPSHOT.read_text())
    if snapshot!=build():
        raise ValueError("invalid V3 snapshot or changed V2")
    return dict(rules=v2.restore()["rules"]+snapshot["inferred"])


def coverage(policy,rows):
    """Count surface opportunities separately from potential antecedents."""
    markers = {r["marker"] for r in policy["rules"] if r.get("inferred") and r["width"]==2}
    frames = []
    seen = defaultdict(list)
    for session,j,role,body in sorted(rows):
        if role!="user":
            continue
        raw = list(v1.tokens(body))
        w = tuple(t[0] for t in raw)
        for i in range(len(w)-2):
            part = w[i+1:i+3]
            if not all(t.isalpha() for t in part):
                continue
            if w[i] in markers and (i+3==len(w) or not w[i+3].isalnum() or
                                    w[i+3] in ("is","are","was","were","cost","costs")):
                previous = seen[session,part]
                frames.append(dict(marker=w[i],session=session,mention=[j,raw[i][1],raw[i+2][2]],
                                   earlier_spans=list(previous)))
            # A 3-word string is not necessarily an entity. Never auto-create inventory.
            if w[i].isalpha() and w[i] not in markers|{"the","a","an"}:
                seen[session,part].append([j,raw[i][1],raw[i+2][2]])
    return frames


def test():
    parent = v2.restore()
    child = restore()
    rules = child["rules"]
    assert len(rules)==13 and rules[:10]==parent["rules"]
    assert compose(child)==compose(parent)
    assert not compose(dict(rules=[r for r in rules if r["marker"]!="the"]))
    assert not compose(dict(rules=[r for r in rules if r["width"]==1]))
    assert not compose(dict(rules=[r for r in rules if r["marker"]!="the" or r["width"]!=1]))
    assert not any(r["side"]=="left" and r.get("inferred") for r in rules)
    # Every pair shares a head. A shorter mention must remain unresolved.
    pairs = [("outdoor solar lamps","indoor reading lamps"),
             ("spare optical adapters","black audio adapters"),
             ("small ceramic pots","large steel pots"),
             ("new network switches","old power switches"),
             ("portable air pumps","electric water pumps"),
             ("large wool rugs","round cotton rugs")]
    scores = defaultdict(int)
    for a,b in pairs:
        for marker in ("those","these","my"):
            for target in (a,b):
                short = marker+" "+" ".join(target.split()[-2:])
                base = [(0,1,"user",a+"."),(0,2,"user",b+".")]
                rows = base+[(0,3,"user",short+" are expensive.")]
                # Direct suffix lookup, with the same declared inventory.
                lookup = [x for x in (a,b) if x.split()[-2:]==short.split()[1:]]
                scores["suffix"]+=int(lookup==[target])
                for tag,policy in (("v2",parent),("v3",child)):
                    links = v1.trace(policy,[a,b],rows)
                    proposed = [x for x in links if x["status"]=="proposed"]
                    assert all(x["choices"]==[target] for x in proposed)
                    scores[tag]+=len(proposed)
                assert len(coverage(child,rows)[0]["earlier_spans"])==1
                assert v1.trace(child,[a,b],base+[(0,3,"user",marker+" "+a.split()[-1]+".")])[0]["status"]=="ambiguous"
                assert v1.trace(child,[a,b,"alternate "+" ".join(target.split()[-2:])],rows)[0]["status"]=="ambiguous"
                assert v1.trace(child,[a,b],base+[(1,3,"user",short+".")])[0]["status"]=="no_prior_name"
                assert not v1.trace(child,[a,b],base+[(0,3,"assistant",short+".")])
                assert v1.trace(child,[a,b],[(0,0,"user",short+".")]+base)[0]["status"]=="no_prior_name"
                assert not v1.trace(child,[a,b],base+[(0,3,"user","our "+" ".join(target.split()[-2:])+".")])
    assert scores=={"v2":0,"v3":36,"suffix":36}
    print("Unseen marker-width pairs",dict(scores),"216 negative checks passed")


if __name__=="__main__":
    if sys.argv[1:]==["freeze"]:
        with SNAPSHOT.open("x") as f:
            f.write(v1.encode(build()))
    else:
        test()
