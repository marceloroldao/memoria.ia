"""Read-only diagnostic for enumerated purchases. No answer replacement."""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

from . import mcn_arithmetic as proc

QA = "49910fc3c04042703d2868a2532949397e94c78cc71a99a329163e126d1d230a"
PAIR = "b8d023ae854f08843d93b625c0b0341c0f675afea8a4b80b64e3675cfae7018f"
DATA = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
VETO = re.compile(r"\b(?:not|never|didn't|would|could|might|if|instead|refund\w*|return\w*|discount\w*|each|per|estimate\w*|about|around|nearly|plan\w*|budget\w*|almost|excluding|plus|tax|shipping)\b",re.I)


def items(question):
    m = re.fullmatch(r"what (?:is|was) the (?:total|combined) (?:cost|price) of (.+?)\??",question.lower())
    if not m:
        return []
    body = re.split(r" i (?:got|purchased|bought)\b",m[1])[0]
    if ", and " not in body:
        return []
    labels = [re.sub(r"^(?:(?:a|an|the|new) )+","",x.strip())
              for x in body.replace(", and ",", ").split(",")]
    if len(set(labels))!=len(labels) or len(labels)<3 or any(
            not re.fullmatch(r"[a-z]+(?: [a-z]+){0,6}",x) for x in labels):
        return []
    return labels


def bind(state,question,sources):
    if proc.route(state,question)!="sum":
        return dict(status="no_sum_route")
    labels = items(question)
    if not labels:
        return dict(status="no_closed_list")
    links = {label:[] for label in labels}
    qualified = set()
    for idx,role,text in sources:
        if role!="user":
            continue
        for amount in proc.AMOUNT.finditer(text):
            start,end = amount.span()
            left = max(text.rfind(c,0,start) for c in ".!?;\n")+1
            right = min([p for c in ".!?;\n" if (p:=text.find(c,end))>=0]+[len(text)])
            sentence = text[left:right]
            for label in labels:
                for hit in re.finditer(r"\b"+re.escape(label)+r"\b",sentence,re.I):
                    a,b = left+hit.start(),left+hit.end()
                    gap = text[b:start] if b<=start else text[end:a]
                    if len(gap)>65 or "$" in gap or re.search(r"[.!?;\n]",gap):
                        continue

                    if b<=start:
                        ok = re.fullmatch(r"[\s,:()\-]*(?:(?:which |it |that )?(?:costs?|was|for|came to|priced at|set me back)(?: me)?\s*)?",gap,re.I)
                    else:
                        ok = re.fullmatch(r"\s+(?:(?:on|for) )?(?:(?:a|an|the|new) )*",gap,re.I)
                        # Prices preceding a noun must be adjacent to it.
                    if b<=start and not ok and not re.search(r"\b(and|or|with|without)\b",gap,re.I):
                        ok = re.fullmatch(
                            r"\s+(?:from [a-z]+(?: [a-z]+){0,6} for|for [a-z]+(?: recently)?, which (?:was|cost))\s+",
                            gap,re.I)
                    if ok:
                        if VETO.search(sentence) or re.match(r"\s+(?:a|an|per|each)\b",text[end:],re.I):
                            qualified.add(label)
                            continue
                        links[label].append([idx,a,b,start,end,proc.amounts(amount.group())[0]])
    if qualified:
        return dict(status="qualified_or_negated",items=sorted(qualified),
                    counts={k:len(v) for k,v in links.items()})
    if any(len(v)!=1 for v in links.values()):
        return dict(status="missing_or_ambiguous",counts={k:len(v) for k,v in links.items()})
    witnesses = {k:v[0] for k,v in links.items()}
    if len({(v[0],v[3]) for v in witnesses.values()})!=len(labels):
        return dict(status="reused_amount")
    return dict(status="candidate",witnesses=witnesses,
                total=sum(w[-1] for w in witnesses.values()),automatic_replacement=False)


def test():
    state = proc.restore()
    count = 0
    for i in range(24):
        q = "What was the combined price of the router, optical cable, and power supply?"
        src = [(0,"user",f"I paid ${i+1} for a router."),(1,"user",f"The optical cable cost ${i+1}."),
               (2,"user",f"I bought a power supply for ${i+4}.")]
        result = bind(state,q,src[::-1])
        assert result["total"]==3*i+6 and bind({"cues":{}},q,src)["status"]=="no_sum_route"
        for bad in (src[:-1],src+src[:1],src[:-1]+[(2,"assistant",src[2][2])],
                    src[:-1]+[(2,"user","I never bought a power supply for $4.")],
                    src[:-1]+[(2,"user","I bought a power supply for $4.50.")]):
            assert bind(state,q,bad)["status"]!="candidate"
            count+=1
    assert bind(state,"How much did I spend in total?",src)["status"]=="no_closed_list"
    richer = [(1,"user","A router from the local store for $25, an optical cable from Acme for $8."),
              (2,"user","I got a power supply for Ana recently, which was $12.")]
    assert bind(state,q,richer)["total"]==45
    assert bind(state,q,richer[:1]+[(2,"user","The power supply cost $12 a pack.")])["status"]=="qualified_or_negated"
    assert bind(state,q,richer[:1]+[(2,"user","The power supply was $12 per unit.")])["status"]=="qualified_or_negated"
    print("PASS: 24 synthetic variations, empty control,",count,"negative checks and open list")


def run(source,qa,pair,out):
    for path,digest in ((source,DATA),(qa,QA),(pair,PAIR)):
        with path.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
                raise ValueError("unexpected input")
    state = proc.restore()
    data = {x["question_id"]:x for x in json.loads(source.read_bytes())}
    out.mkdir(parents=True,exist_ok=False)
    from .mcn_package_trail import evaluate
    from .mcn_reference_memory import restore, trace
    from .mcn_reference_growth import restore as restore_growth
    from .mcn_reference_memory import words
    memory = restore()
    from .mcn_reference_composition import restore as restore_composition, coverage
    expanded = restore_growth()
    from .mcn_identity_probe import inspect_frames
    composed = restore_composition()
    added = {r["marker"] for r in expanded["rules"]} - {r["marker"] for r in memory["rules"]}
    results = []
    with zipfile.ZipFile(qa) as z, zipfile.ZipFile(pair) as p:
        for i in range(108):
            case = json.loads(z.read(f"case-{i:02d}.json"))
            prediction = json.loads(p.read(f"blind-{i:03d}.json"))
            qid = case["question_id"]
            assert prediction["question_id"]==qid
            entry = data[qid]
            turns = [t for session in entry["haystack_sessions"] for t in session]
            session_by_turn = [si for si,session in enumerate(entry["haystack_sessions"]) for _ in session]
            for arm in ("dense14","rare_capped"):
                indices = case["arms"][arm]["indices"]
                src = [(j,turns[j]["role"],turns[j]["content"]) for j in indices]
                result = bind(state,entry["question"],src)
                # Coverage only. Do not infer a product from an unlabeled word.
                markers = []
                for j,role,body in src:
                    if role!="user":
                        continue
                    w = words(body)
                    for k in range(len(w)-2):
                        if w[k] in added and w[k+1].isalpha() and w[k+2] in ("is","are","was","were","cost","costs","custam","custou","são"):
                            markers.append([j,k,w[k]])
                result["new_marker_positions"] = markers
                scoped = [(session_by_turn[j],j,role,body) for j,role,body in src]
                result["composition_frames"] = coverage(composed,scoped)
                result["identity_review"] = inspect_frames(scoped,result["composition_frames"])
                if result["status"]=="missing_or_ambiguous":
                    result["composition_links"] = trace(composed,items(entry["question"]),scoped)
                    labels = items(entry["question"])
                    result["trails"] = evaluate(labels,scoped)
                    result["learned_links"] = trace(memory,labels,scoped)
                    result["growth_links"] = trace(expanded,labels,scoped)
                    result["empty_links"] = trace({"rules":[]},labels,scoped)
                    result["baseline_links"] = trace({"rules":[dict(marker="the",side="right",width=1)]},labels,scoped)
                check = prediction["audit"][arm]
                if "computed" in check:
                    result["proposal_sum"] = check["computed"]
                    result["original_claim"] = check["claimed"]
                    result["nearby"] = [turns[j]["content"][max(0,a-48):b+30]
                        for refs in check["user_offsets"].values() for j,a,b in refs]
                results.append(dict(question_id=qid,arm=arm,**result))
    assert len({r["question_id"] for r in results})==108
    (out/"blind.json").write_text(json.dumps(results,indent=2))
    review = [dict(r,reference=data[r["question_id"]]["answer"]) for r in results
              if r["status"]=="candidate" or "computed" in r or "proposal_sum" in r]
    (out/"review.json").write_text(json.dumps(review,indent=2))
    print("Reviewed",len(results),"selections,",len(review),"flagged")


if __name__=="__main__":
    if sys.argv[1:]==["self-test"]:
        test()
    else:
        run(*map(Path,sys.argv[1:]))
