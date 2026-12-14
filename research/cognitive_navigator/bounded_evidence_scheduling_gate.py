"""M14.4: bounded-lead and cached evidence scheduling."""
from collections import defaultdict
from random import Random
import json
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,join
from .global_conjunctive_budget_gate import certificate,truth,ARMS as FIXED_ARMS,BUDGETS,CUTOFF
from .incremental_conjunctive_certificate_gate import Certificate,ReportingProofs
from .evidence_guided_scheduling_gate import fixture as prior_fixture,KINDS as PRIOR_KINDS,guided_choice
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-bounded-evidence-scheduling-v1"
SEEDS=range(140401,140409)
WIDTHS=(24,48)
KINDS=PRIOR_KINDS+("misleading_candidates","misleading_disjoint")
ARMS=FIXED_ARMS+("evidence_guided","bounded_guided","bounded_cached")
LEAD=8

def fixture(seed,width,kind):
    if kind in PRIOR_KINDS:return prior_fixture(seed,width,kind)
    rng=Random(seed*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    a,b,shared=token(),token(),token();rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id=f"p{len(rows):06d}"))
    for i in range(width):
        x=token();add(a,"connected_to",x)
        add(x,TERMINAL,shared if i==0 else token())
    for i in range(3):
        x=token();add(b,"connected_to",x)
        add(x,TERMINAL,shared if kind=="misleading_candidates" and i==2 else token())
    roots=[a,b];rng.shuffle(roots)
    return rows,roots

def bounded_choice(cert,exs,adj,roots,m,certified,cache,cached):
    live=[i for i,x in enumerate(exs) if x.frames]
    m["scheduler_checks"]+=len(exs)
    assert live
    least=min(exs[i].inspected for i in live)
    if certified:return min(live,key=lambda i:(exs[i].inspected,i))
    eligible=[i for i in live if exs[i].inspected<least+LEAD]
    m["lead_checks"]+=len(live);m["lead_exclusions"]+=len(live)-len(eligible)
    m["guided_decisions"]+=1
    candidates=cert.upper if cert.upper is not None else cert.counts.keys()
    if not candidates:
        m["guided_no_candidates"]+=1
        return min(eligible,key=lambda i:(len(adj.get(roots[i],())),exs[i].inspected,i))
    # Distinct endpoint insertion and exhaustion are the only operations that
    # can change the candidate set or any membership score at this snapshot.
    version=(cert.endpoint_updates,cert.exhaustions)
    def missing(i):
        score=0
        for e in candidates:
            m["candidate_visits"]+=1
            score+=int(e not in cert.seen[i])
        return score
    if cached:
        if cache.get("version")!=version:
            cache["version"]=version;cache["scores"]={};m["cache_invalidations"]+=1
        for i in eligible:
            if i not in cache["scores"]:
                cache["scores"][i]=missing(i);m["cache_rebuilds"]+=1
            else:m["cache_hits"]+=1
        scores=cache["scores"]
        m["peak_cache_entries"]=max(m["peak_cache_entries"],len(scores))
    else:scores={i:missing(i) for i in eligible}
    return min(eligible,key=lambda i:(-scores[i],exs[i].inspected,len(adj.get(roots[i],())),i))

def run_arm(adj,roots,ref,arm):
    cert=Certificate(len(roots))
    exs=[SharedExplorer(adj,s) for s in roots]
    for i,x in enumerate(exs):x.proofs=ReportingProofs(cert,i)
    order=list(range(len(exs)))
    if arm=="smallest_first":order.sort(key=lambda i:(len(adj.get(roots[i],())),i))
    rr=0;spent=0;first=None;cache={};trace=[]
    m=dict(cases=1,exact_final=0,checkpoints=0,exact_certificates=0,unsafe=0,
           baseline_queries=0,baseline_obligation_visits=0,baseline_path_visits=0,
           incremental_queries=0,proof_events=0,endpoint_updates=0,repeat_endpoints=0,
           intersection_visits=0,upper_checks=0,exhaustions=0,peak_entries=0,
           first_certificate_edges=0,full_edges=0,early_certificate=0,scheduler_checks=0,
           first_baseline_path_visits=0,first_incremental_events=0,first_incremental_intersection_visits=0,
           guided_decisions=0,guided_no_candidates=0,candidate_visits=0,first_candidate_visits=0,first_scheduler_checks=0,
           lead_checks=0,lead_exclusions=0,cache_invalidations=0,cache_rebuilds=0,cache_hits=0,peak_cache_entries=0)
    def check():
        nonlocal first
        m["baseline_queries"]+=1
        m["baseline_obligation_visits"]+=len(exs)
        m["baseline_path_visits"]+=sum(len(x.proofs) for x in exs)
        expected=certificate(exs);actual=cert.outcome()
        assert actual==expected and actual in ("incomplete",truth(ref))
        m["exact_certificates"]+=1
        m["peak_entries"]=max(m["peak_entries"],cert.footprint())
        if actual!="incomplete" and first is None:
            first=spent;m["first_baseline_path_visits"]=m["baseline_path_visits"]
            m["first_incremental_events"]=cert.events
            m["first_incremental_intersection_visits"]=cert.intersection_visits
            m["first_candidate_visits"]=m["candidate_visits"];m["first_scheduler_checks"]=m["scheduler_checks"]
        return actual
    check()
    for cap in BUDGETS:
        while spent<cap and any(x.frames for x in exs):
            if arm in ("bounded_guided","bounded_cached"):
                i=bounded_choice(cert,exs,adj,roots,m,first is not None,cache,arm=="bounded_cached")
            elif arm=="evidence_guided":
                i=guided_choice(cert,exs,adj,roots,m,first is not None)
            elif arm=="round_robin":
                for _ in exs:
                    i=rr;rr=(rr+1)%len(exs);m["scheduler_checks"]+=1
                    if exs[i].frames:break
                else:raise AssertionError("no runnable obligation")
            else:
                for i in order:
                    m["scheduler_checks"]+=1
                    if exs[i].frames:break
                else:raise AssertionError("no runnable obligation")
            trace.append(i)
            x=exs[i];before=x.inspected;x.advance(1);delta=x.inspected-before
            assert delta in (0,1) and (delta or not x.frames)
            spent+=delta
            if not x.frames:cert.exhaust(i)
            check()
        s=check();m["checkpoints"]+=1
        partial=join([x.proofs for x in exs]);complete=not any(x.frames for x in exs)
        for e,ps in partial.items():
            assert e in ref and all(p<=q for p,q in zip(ps,ref[e]))
        assert spent<=cap and spent==sum(x.inspected for x in exs)
        if complete:assert partial==ref and s==truth(ref)
    assert complete and first is not None and len(cert.complete)==len(roots)
    assert cert.lower==set(ref) and cert.upper==set(ref)
    assert cert.events==sum(len(x.proofs) for x in exs)
    assert cert.endpoint_updates==sum(len({e for e,_ in x.proofs}) for x in exs)
    assert cert.events==cert.endpoint_updates+cert.repeat_endpoints
    m.update(exact_final=1,first_certificate_edges=first,full_edges=spent,early_certificate=int(first<spent),
        incremental_queries=cert.queries,proof_events=cert.events,endpoint_updates=cert.endpoint_updates,
        repeat_endpoints=cert.repeat_endpoints,intersection_visits=cert.intersection_visits,
        upper_checks=cert.upper_checks,exhaustions=cert.exhaustions)
    return m,trace

def evaluate(seed,width,kind):
    rows,roots=fixture(seed,width,kind)
    adj=defaultdict(list)
    for e in projection(core(rows)):adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ref=join([reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots])
    assert truth(ref)==("unresolved" if kind in ("empty_small","disjoint_small","deceptive_missing","misleading_disjoint") else "ambiguous" if kind in ("early_ambiguity","dense_ambiguity") else "unique")
    runs={a:run_arm(adj,roots,ref,a) for a in ARMS}
    assert runs["bounded_guided"][1]==runs["bounded_cached"][1]
    result={a:r[0] for a,r in runs.items()}
    assert result["bounded_cached"]["candidate_visits"]<=result["bounded_guided"]["candidate_visits"]
    assert result["bounded_cached"]["first_certificate_edges"]==result["bounded_guided"]["first_certificate_edges"]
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
        assert m["cases"]==m["exact_final"]==208 and m["checkpoints"]==1040
        assert m["unsafe"]==0 and m["exact_certificates"]==m["baseline_queries"]==m["incremental_queries"]
        assert m["repeat_endpoints"]>0 and m["proof_events"]+m["intersection_visits"]<m["baseline_path_visits"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
