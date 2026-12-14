"""M14.1: global inspection budget and certified conjunctive outcomes."""
from collections import defaultdict
from random import Random
import json
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,join
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-global-conjunctive-budget-v1"
SEEDS=range(140101,140109)
WIDTHS=(24,48)
KINDS=("empty_small","disjoint_small","early_unique","early_ambiguity","late_shared","symmetric","triple")
ARMS=("sequential","round_robin","smallest_first")
BUDGETS=(4,16,64,256,1024)
CUTOFF=3

def fixture(seed,width,kind):
    rng=Random(seed*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    a,b,c=token(),token(),token()
    roots=[token() for _ in range(3 if kind in ("disjoint_small","triple") else 2)]
    widths=[width,2] if kind!="symmetric" else [width,width]
    if len(roots)==3:widths.append(3)
    rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"p{len(rows):06d}"))
    for j,(root,n) in enumerate(zip(roots,widths)):
        for i in range(n):
            x,y=token(),token()
            add(root,"connected_to",x);add(x,"located_at",y)
            end=None
            if kind=="empty_small":
                if j==0 and i==0:end=a
            elif kind=="disjoint_small":
                if i==0:end=(a,b,c)[j]
            elif kind=="early_unique":
                if i==0:end=a
                elif j==0 and i==n-1:end=b
            elif kind=="early_ambiguity":
                if i in (0,1):end=(a,b)[i]
            elif kind in ("late_shared","symmetric","triple"):
                if i==n-1:end=a
                elif i==0:end=token()
            if end is not None:add(y,TERMINAL,end)
            else:add(y,"mentions",token())
    rng.shuffle(roots)
    return rows,roots

def certificate(exs):
    endpoints=[{e for e,_ in x.proofs} for x in exs]
    lower=set.intersection(*endpoints)
    exhausted=[es for x,es in zip(exs,endpoints) if not x.frames]
    upper=set.intersection(*exhausted) if exhausted else None
    if len(lower)>=2:return "ambiguous"
    if upper is not None and not upper:return "unresolved"
    if upper is not None and len(upper)==1 and lower==upper:return "unique"
    return "incomplete"

def truth(ref):
    return "ambiguous" if len(ref)>1 else "unique" if ref else "unresolved"

def run_arm(adj,roots,ref,arm):
    exs=[SharedExplorer(adj,s) for s in roots]
    order=list(range(len(exs)))
    if arm=="smallest_first":order.sort(key=lambda i:(len(adj.get(roots[i],())),i))
    rr=0;spent=0;first=None;first_complete=None
    m=dict(cases=1,checkpoints=0,certified_checkpoints=0,partial_checkpoints=0,unsafe=0,
           exact_final=0,first_certificate_edges=0,full_edges=0,early_certificate=0,
           decisions=0,scheduler_checks=0,degree_reads=len(roots) if arm=="smallest_first" else 0,
           certificate_checks=0,certificate_obligation_visits=0,certificate_path_visits=0,
           first_certificate_decisions=0,first_certificate_checks=0,first_certificate_path_visits=0,
           certified_at_4=0,certified_at_16=0,certified_at_64=0,certified_at_256=0,certified_at_1024=0)
    def inspect_certificate():
        nonlocal first
        m["certificate_checks"]+=1
        m["certificate_obligation_visits"]+=len(exs)
        m["certificate_path_visits"]+=sum(len(x.proofs) for x in exs)
        s=certificate(exs)
        assert s in ("incomplete",truth(ref))
        if s!="incomplete" and first is None:
            first=spent;m["first_certificate_decisions"]=m["decisions"]
            m["first_certificate_checks"]=m["certificate_checks"]
            m["first_certificate_path_visits"]=m["certificate_path_visits"]
        return s
    inspect_certificate()
    for cap in BUDGETS:
        while spent<cap and any(x.frames for x in exs):
            if arm=="round_robin":
                for _ in exs:
                    i=rr;rr=(rr+1)%len(exs);m["scheduler_checks"]+=1
                    if exs[i].frames:break
                else:raise AssertionError("no runnable obligation")
            else:
                for i in order:
                    m["scheduler_checks"]+=1
                    if exs[i].frames:break
                else:raise AssertionError("no runnable obligation")
            x=exs[i];before=x.inspected
            x.advance(1);delta=x.inspected-before
            assert delta in (0,1) and (delta or not x.frames)
            spent+=delta;m["decisions"]+=1
            inspect_certificate()
        complete=not any(x.frames for x in exs)
        if complete and first_complete is None:first_complete=spent
        partial=join([x.proofs for x in exs])
        for e,ps in partial.items():
            assert e in ref and all(p<=q for p,q in zip(ps,ref[e]))
        s=inspect_certificate()
        m["checkpoints"]+=1;m["partial_checkpoints"]+=int(not complete)
        m["certified_checkpoints"]+=int(s!="incomplete")
        m["certified_at_"+str(cap)]+=int(s!="incomplete")
        m["unsafe"]+=int(s not in ("incomplete",truth(ref)))
        assert spent<=cap and spent==sum(x.inspected for x in exs)
        if complete:assert partial==ref and s==truth(ref)
    assert complete and first is not None and first_complete==spent
    m["exact_final"]=1;m["first_certificate_edges"]=first;m["full_edges"]=spent
    m["early_certificate"]=int(first<spent)
    return m

def evaluate(seed,width,kind):
    rows,roots=fixture(seed,width,kind)
    active=projection(core(rows));adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    refs=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    ref=join(refs)
    assert truth(ref)==("unresolved" if kind in ("empty_small","disjoint_small") else "ambiguous" if kind=="early_ambiguity" else "unique")
    result={a:run_arm(adj,roots,ref,a) for a in ARMS}
    assert len({m["full_edges"] for m in result.values()})==1
    return result

def main():
    cases=defaultdict(list)
    for seed in SEEDS:
        for width in WIDTHS:
            for kind in KINDS:cases[kind].append(evaluate(seed,width,kind))
    def summarize(rs):
        return {a:{k:sum(r[a][k] for r in rs) for k in rs[0][a]} for a in ARMS}
    summary={k:summarize(v) for k,v in cases.items()}
    summary["all"]=summarize([r for v in cases.values() for r in v])
    for m in summary["all"].values():
        assert m["cases"]==m["exact_final"]==112 and m["checkpoints"]==560
        assert m["unsafe"]==0 and m["early_certificate"]>0
        assert m["first_certificate_edges"]<=m["full_edges"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
