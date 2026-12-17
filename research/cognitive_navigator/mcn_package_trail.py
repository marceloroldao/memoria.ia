"""Shadow procedure for explicit package prices. Positions are original character offsets."""
from collections import defaultdict
import sys

NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(),range(1,11)))
UNITS = {"pack","bag","box","bottle","package"}
NEGATIVE = set("not never no didn't don't might would could if instead returned return refunded discount plan planned want need estimate about around almost".split())


def tokens(text):
    i = 0
    while i < len(text):
        start = i
        i += 1
        if text[start].isspace():
            continue
        if text[start].isalnum():
            while i < len(text) and (text[i].isalnum() or text[i] in "'’"):
                i += 1
        yield text[start:i].casefold().replace("’","'"),start,i


def trail(label,labels,rows):
    name = label.split()
    head = name[-1]
    if sum(x.split()[-1]==head for x in labels)!=1:
        return dict(status="competing_names")
    anchors = defaultdict(list)
    adjustments = defaultdict(list)
    package_mentions = defaultdict(list)
    prices, quantities, conflicts = [],[],[]
    for session,j,role,text in sorted(rows):
        if role!="user":
            continue
        raw = list(tokens(text))
        ws = [x[0] for x in raw]
        # Conservative veto for anaphoric corrections outside the original sentence.
        if {"return","returned","refunded","refund","cancelled","canceled","correction",
            "mistake","exchanged","actually","instead"} & set(ws):
            adjustments[session].append(j)
        for k,w in enumerate(ws):
            unit = "box" if w=="boxes" else w.removesuffix("s")
            if unit in UNITS:
                package_mentions[session,unit].append((j,raw[k][1]))
        for k,w in enumerate(ws):
            if w != head:
                continue
            start = k-len(name)+1
            full = start>=0 and ws[start:k+1]==name
            short = not full and k>0 and ws[k-1]=="the"
            if not full and not short:
                conflicts.append((j,"other_name"))
                continue
            pos = start if full else k-1
            left = max([i+1 for i in range(pos) if ws[i] in ".!?;"]+[0])
            right = next((i for i in range(k+1,len(ws)) if ws[i] in ".!?;"),len(ws))
            if NEGATIVE.intersection(ws[left:right]) or ws[right:right+1]==["?"]:
                conflicts.append((j,"qualifier_or_question"))
                continue
            if full:
                anchors[session].append([j,raw[pos][1],raw[k][2]])
            ref = anchors[session][-1] if anchors[session] else None
            # Quantity must be an explicit first-person purchase of this item.
            prefix = ws[left:pos]
            if len(prefix)>=5 and prefix[-5]=="i" and prefix[-4] in ("bought","purchased","got") and prefix[-1]=="of":
                n,unit = prefix[-3:-1]
                qty = NUMBERS.get(n,int(n) if n.isdigit() and n.isascii() and len(n)<=4 else 0)
                unit = "box" if unit=="boxes" else unit.removesuffix("s")
                if unit in UNITS and qty>0 and ref:
                    quantities.append((session,unit,qty,[j,raw[pos-5][1],raw[k][2]],raw[pos-2][1]))
            after = ws[k+1:]
            if len(after)<5 or after[0] not in ("are","is","cost","costs","were","was") or after[1]!="$":
                continue
            value,rate,unit = after[2:5]
            if not (value.isascii() and value.isdigit() and len(value)<=6 and rate in ("a","per") and unit in UNITS):
                conflicts.append((j,"unsupported_price"))
                continue
            if after[5:] and after[5] not in (".","!",";"):
                conflicts.append((j,"qualified_rate"))
                continue
            prices.append(dict(session=session,unit=unit,price=int(value),anchor=ref,
                               mention=[j,raw[pos][1],raw[k][2]],price_span=[j,raw[k+2][1],raw[k+5][2]]))
    if conflicts:
        return dict(status="ambiguous_or_qualified",conflicts=sorted(set(conflicts)),
                    observed_rates=prices,explicit_purchase_count=len(quantities))
    if len(prices)!=1:
        return dict(status="no_unique_price",count=len(prices))
    p = prices[0]
    if not p["anchor"]:
        return dict(status="unresolved_reference",**p)
    if not quantities:
        return dict(status="quantity_missing",**p)
    if len(quantities)!=1 or quantities[0][:2]!=(p["session"],p["unit"]):
        return dict(status="quantity_conflict",**p)
    _,_,qty,span,unit_position = quantities[0]
    if adjustments[p["session"]]:
        return dict(status="possible_adjustment",turns=adjustments[p["session"]],**p)
    j,_,end = p["price_span"]
    expected = {(span[0],unit_position),(j,end-len(p["unit"]))}
    if set(package_mentions[p["session"],p["unit"]])!=expected:
        return dict(status="extra_package_mention",**p)
    return dict(status="subtotal_candidate",quantity=qty,quantity_span=span,subtotal=qty*p["price"],**p)


def evaluate(labels,rows):
    return {label:trail(label,labels,rows) for label in labels if len(label.split())>1}


def test():
    n = 0
    for item in ("coffee beans","steel screws","paper clips","garden seeds"):
        head = item.split()[-1]
        for qty in (1,2,7):
            def check(a,b,session=0,role="user",extra=()):
                rows = [(0,1,"user",a),(session,2,role,b),*extra]
                x = trail(item,[item],rows)
                assert x==trail(item,[item],rows[::-1])
                return x
            a = f"I bought {qty} packs of {item}."
            b = f"The {head} are $12 a pack."
            result = check(a,b)
            assert result["subtotal"]==12*qty
            assert check(f"I like {item}.",b)["status"]=="quantity_missing"
            assert check(a,b,1)["status"]=="unresolved_reference"
            for bad in (check(a,b,role="assistant"),check(a,b.replace("pack","box")),
                        check(a,b,extra=[(0,3,"user",a)]),check(a,b,extra=[(0,3,"user",b)]),
                        check(a,b,extra=[(0,3,"user","I bought other "+head+".")]),
                        check(a,b.replace("$12","$12.50")),check(a,"I think "+b+"?"+b),
                        check("I never bought 2 packs of "+item+".",b)):
                assert "subtotal" not in bad
            assert trail(item,[item,"other "+head],[])["status"]=="competing_names"
            assert check(a+" I returned one.",b)["status"]=="possible_adjustment"
            assert check(a,b,extra=[(0,3,"user","I bought another pack.")])["status"]=="extra_package_mention"
            assert check(a,b,extra=[(1,3,"user","I returned one.")])["subtotal"]==qty*12
            assert check(a,b,extra=[(0,3,"assistant","I returned one.")])["subtotal"]==qty*12
            blocked = check(a,b,extra=[(0,3,"user","What if I need more "+item+"?")])
            assert "subtotal" not in blocked and blocked["observed_rates"][0]["price"]==12
            n+=1
    print("PASS",n,"package scenarios with negative and ordering controls")


if __name__=="__main__":
    test()
