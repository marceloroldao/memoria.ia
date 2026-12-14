"""M14.2: incremental conjunction certificate, exact per-advance parity."""
from collections import defaultdict
from random import Random
import json
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,join
from .global_conjunctive_budget_gate import fixture as prior_fixture,certificate,truth,ARMS,BUDGETS,CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-incremental-conjunctive-certificate-v1"
SEEDS=range(140201,140209)
WIDTHS=(24,48)
KINDS=("empty_small","disjoint_small","early_unique","early_ambiguity","late_shared","symmetric","triple","dense_witnesses","dense_ambiguity")

def fixture(seed,width,kind):
    if not kind.startswith("dense_"):return prior_fixture(seed,width,kind)
    rng=Random(seed*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    a,b=token(),token();roots=[token() for _ in range(3)];rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id=f"p{len(rows):06d}"))
    for root,n in zip(roots,(width,width//2,width//4)):
        for i in range(n):
            x,y=token(),token()
            add(root,"connected_to",x);add(x,"located_at",y)
            add(y,TERMINAL,b if kind=="dense_ambiguity" and i%2 else a)
    rng.shuffle(roots)
    return rows,roots

class Certificate:
    """Append-only endpoint witnesses, monotonic exhaustion at fixed snapshot."""
    def __init__(self,n):
        self.n=n;self.seen=[set() for _ in range(n)]
        self.counts={};self.lower=set();self.upper=None
        self.complete=set();self.events=0;self.endpoint_updates=0
        self.repeat_endpoints=0;self.intersection_visits=0;self.exhaustions=0
        self.queries=0;self.upper_checks=0
    def witness(self,i,e):
        assert i not in self.complete
        self.events+=1
        if e in self.seen[i]:
            self.repeat_endpoints+=1;return
        self.seen[i].add(e);self.endpoint_updates+=1
        count=self.counts.get(e,0)+1;self.counts[e]=count
        if count==self.n:self.lower.add(e)
    def exhaust(self,i):
        if i in self.complete:return
        self.complete.add(i);self.exhaustions+=1
        if self.upper is None:
            self.intersection_visits+=len(self.seen[i]);self.upper=set(self.seen[i])
        else:
            self.intersection_visits+=len(self.upper)
            self.upper={e for e in self.upper if e in self.seen[i]}
    def outcome(self):
        self.queries+=1
        if len(self.lower)>=2:return "ambiguous"
        if self.upper is not None and not self.upper:return "unresolved"
        if self.upper is not None and len(self.upper)==1:
            self.upper_checks+=1
            if next(iter(self.upper)) in self.lower:return "unique"
        return "incomplete"
    def footprint(self):
        # Logical entries, not Python bytes or RSS. Count duplicated indices.
        return sum(map(len,self.seen))+len(self.counts)+len(self.lower)+len(self.upper or ())+len(self.complete)

class ReportingProofs(set):
    def __init__(self,cert,i):
        super().__init__();self.cert=cert;self.i=i
    def add(self,p):
        if p not in self:
            super().add(p);self.cert.witness(self.i,p[0])

def run_arm(adj,roots,ref,arm):
    cert=Certificate(len(roots))
    exs=[SharedExplorer(adj,s) for s in roots]
    for i,x in enumerate(exs):x.proofs=ReportingProofs(cert,i)
    order=list(range(len(exs)))
    if arm=="smallest_first":order.sort(key=lambda i:(len(adj.get(roots[i],())),i))
    rr=0;spent=0;first=None
    m=dict(cases=1,exact_final=0,checkpoints=0,exact_certificates=0,unsafe=0,
           baseline_queries=0,baseline_obligation_visits=0,baseline_path_visits=0,
           incremental_queries=0,proof_events=0,endpoint_updates=0,repeat_endpoints=0,
           intersection_visits=0,upper_checks=0,exhaustions=0,peak_entries=0,
           first_certificate_edges=0,full_edges=0,early_certificate=0,scheduler_checks=0,
           first_baseline_path_visits=0,first_incremental_events=0,first_incremental_intersection_visits=0)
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
        return actual
    check()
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
    return m

def evaluate(seed,width,kind):
    rows,roots=fixture(seed,width,kind)
    adj=defaultdict(list)
    for e in projection(core(rows)):adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ref=join([reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots])
    assert truth(ref)==("unresolved" if kind in ("empty_small","disjoint_small") else "ambiguous" if kind in ("early_ambiguity","dense_ambiguity") else "unique")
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
        assert m["cases"]==m["exact_final"]==144 and m["checkpoints"]==720
        assert m["unsafe"]==0 and m["exact_certificates"]==m["baseline_queries"]==m["incremental_queries"]
        assert m["repeat_endpoints"]>0 and m["proof_events"]+m["intersection_visits"]<m["baseline_path_visits"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
