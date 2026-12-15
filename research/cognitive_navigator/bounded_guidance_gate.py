"""M15.3: compiled conditional skill with bounded guided exploration.
No pruning, no restart, and no learned completeness certificate.
"""
from collections import Counter,defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json,sys
from . import contextual_navigation_skill_gate as prev
from .latest_slot_recovery_gate import core,projection
from .variable_route_discovery_gate import reference,proof_valid,TRANSIT,TERMINAL,status
from .typed_endpoint_discovery_gate import reference_active
from .budgeted_route_discovery_gate import LIMIT

PROTOCOL="mcn-bounded-guidance-v1"
SEEDS=tuple(range(153201,153207))
KINDS=prev.KINDS
CAPS=prev.CAPS
ARMS=("typed","context","compiled","bounded","unguided")
GUIDE_BUDGET=8
REPEATS=3
PREDS=prev.PREDS
BITS={p:1<<i for i,p in enumerate(PREDS)}
WORK=("index_reads","context_reads","feature_reads","rule_reads","ranking_reads","inspections","switch_checks","suffix_reads")

def compile_skill(skill):
    rules=prev.priority_rules(skill);table={}
    for context,prefix in sorted({(c,p) for c,p,_ in rules}):
        for mask in range(1,1<<len(PREDS)):
            ops=[op for op in PREDS if BITS[op]&mask]
            if len(ops)<2:continue
            scores={}
            for op in ops:
                a,s=rules.get((context,prefix,op),(0,0))
                scores[op]=(Fraction(s+1,a+2),a)
            ordered=sorted(scores,key=lambda op:(-scores[op][0],op))
            first,second=ordered[:2]
            if scores[first][1]>=prev.MIN_SUPPORT and scores[first][0]-scores[second][0]>=prev.MARGIN:
                table[context,prefix,mask]={op:i for i,op in enumerate(ordered)}
    return table

class Nav:
    def __init__(self,edges,root,mode,rules,table):
        self.mode=mode;self.rules=rules;self.table=table;self.m=Counter()
        self.adj=defaultdict(list)
        for e in edges:self.adj[e.subject].append(e);self.m["index_reads"]+=1
        # All arms pay identical adjacency initialization.
        self.context=None
        if mode in ("context","compiled","bounded"):
            self.context=prev.signature(self.adj[root]);self.m["context_reads"]+=len(self.adj[root])
        self.known=self.context in {c for c,_,_ in table} if self.context is not None else False
        # Context membership is compiled once outside per-node ranking.
        self.m["rule_reads"]+=int(self.context is not None)
        self.frames=[[root,(root,),(),(),None,0]]
        self.orders={};self.proofs=set();self.first=None;self.first_work=None;self.first_ns=None
        self.ambiguity=None;self.elapsed=0;self.switched=False
    def work(self):return sum(self.m[k] for k in WORK)
    def typed_key(self,e):
        self.m["ranking_reads"]+=1
        return (e.predicate not in TRANSIT|{TERMINAL},e.predicate!=TERMINAL,e.evidence_id)
    def order(self,node,prefix):
        mode="typed" if self.switched or self.mode=="unguided" else self.mode
        key=(node,prefix,mode)
        if key in self.orders:return self.orders[key]
        es=self.adj[node];priority=None
        if mode=="context":
            ops=sorted({e.predicate for e in es if e.predicate in TRANSIT});self.m["feature_reads"]+=len(es)
            scores={}
            for op in ops:
                a,s=self.rules.get((self.context,prefix,op),(0,0));self.m["rule_reads"]+=1
                scores[op]=(Fraction(s+1,a+2),a)
            if len(scores)>=2:
                order=sorted(scores,key=lambda op:(-scores[op][0],op));a,b=order[:2]
                if scores[a][1]>=prev.MIN_SUPPORT and scores[a][0]-scores[b][0]>=prev.MARGIN:
                    priority={op:i for i,op in enumerate(order)}
        elif mode in ("compiled","bounded") and self.known:
            mask=0
            for e in es:mask|=BITS.get(e.predicate,0);self.m["feature_reads"]+=1
            self.m["rule_reads"]+=1;priority=self.table.get((self.context,prefix,mask))
        if mode in ("context","compiled","bounded"):
            self.m["guided_nodes" if priority is not None else "fallback_nodes"]+=1
        if priority is None:ordered=sorted(es,key=self.typed_key)
        else:
            def rank(e):
                self.m["ranking_reads"]+=1
                return (e.predicate not in TRANSIT|{TERMINAL},e.predicate!=TERMINAL,priority.get(e.predicate,len(priority)),e.evidence_id)
            ordered=sorted(es,key=rank)
        self.orders[key]=ordered
        return ordered
    def switch(self):
        self.switched=True;self.m["switches"]+=1
        self.m["switch_after_witness" if self.first is not None else "switch_after_budget"]+=1
        # Preserve every consumed edge and reorder only unexamined suffixes.
        # No replay of inspected edges or reuse of a stale guided order.
        for frame in self.frames:
            if frame[4] is not None:
                rest=frame[4][frame[5]:];self.m["suffix_reads"]+=len(rest)
                frame[4]=sorted(rest,key=self.typed_key);frame[5]=0
        self.orders.clear()
    def advance(self,budget):
        t=perf_counter_ns();count=0
        while self.frames:
            node,nodes,ids,prefix,es,i=self.frames[-1]
            if len(ids)>=LIMIT or (es is None and not self.adj[node]) or (es is not None and i>=len(es)):
                self.frames.pop();continue
            if count>=budget:break
            if es is None:
                es=self.order(node,prefix);self.frames[-1][4]=es
            e=es[i];self.frames[-1][5]=i+1;count+=1;self.m["inspections"]+=1
            if self.mode in ("bounded","unguided") and not self.switched:
                self.m["guided_phase_inspections"]+=1;self.m["switch_checks"]+=1
            if e.object not in nodes:
                path=ids+(e.evidence_id,);pp=prefix+(e.predicate,)
                if e.predicate==TERMINAL:
                    self.proofs.add((e.object,path))
                    if self.first is None:
                        self.first=self.m["inspections"];self.first_work=self.work();self.first_ns=self.elapsed+perf_counter_ns()-t
                    if self.ambiguity is None and len({v for v,_ in self.proofs})>=2:self.ambiguity=self.m["inspections"]
                elif e.predicate in TRANSIT and len(path)<LIMIT:
                    self.frames.append([e.object,nodes+(e.object,),path,pp,None,0])
            if self.mode in ("bounded","unguided") and not self.switched and (self.first is not None or self.m["guided_phase_inspections"]>=GUIDE_BUDGET):
                self.switch()
        self.elapsed+=perf_counter_ns()-t
        complete=not self.frames
        return dict(proofs=frozenset(self.proofs),complete=complete,outcome="ambiguous" if status(self.proofs)=="ambiguous" else status(self.proofs) if complete else "incomplete")

def run_case(rows,root,cutoff,rules,table,seed,rep):
    ref=reference(rows,root,cutoff,TRANSIT,TERMINAL,LIMIT);expected=status(ref)
    admitted={r["id"]:r for r in reference_active(rows,cutoff)};edges=projection(core(rows))
    assert {e.evidence_id for e in edges}==set(admitted)
    result={};order=list(ARMS);Random(seed*101+rep).shuffle(order)
    for arm in order:
        t=perf_counter_ns();x=Nav(edges,root,arm,rules,table);x.elapsed=perf_counter_ns()-t
        last=0
        for cap in CAPS:
            p=x.advance(cap-last);last=cap
            assert x.m["inspections"]<=cap and p["proofs"]<=ref
            assert all(proof_valid(q,admitted,root,TRANSIT,TERMINAL,LIMIT) for q in p["proofs"])
            assert p["outcome"] in ("incomplete",expected)
            if p["complete"]:assert p["proofs"]==ref
        assert p["complete"] and p["proofs"]==ref
        assert (x.first is not None)==bool(ref)
        assert x.m["guided_phase_inspections"]<=GUIDE_BUDGET
        result[arm]=dict(x.m,first=x.first or 0,first_work=x.first_work or 0,first_ns=x.first_ns or 0,
            total_work=x.work(),elapsed_ns=x.elapsed,ambiguity=x.ambiguity or 0,positive=int(bool(ref)))
    assert len({v["inspections"] for v in result.values()})==1
    # Compiling the same conditional rule must preserve all priority decisions.
    assert result["context"]["first"]==result["compiled"]["first"]
    assert result["context"]["ambiguity"]==result["compiled"]["ambiguity"]
    assert result["typed"]["first"]==result["unguided"]["first"]
    return result

def main():
    skill_path=Path(__file__).with_name("m15_2_frozen_contextual_skill.json")
    raw=skill_path.read_bytes();skill=json.loads(raw);assert not set(skill["training_seeds"])&set(SEEDS)
    t=perf_counter_ns();rules=prev.priority_rules(skill);table=compile_skill(skill);compile_ns=perf_counter_ns()-t
    encoded=prev.canonical([dict(context=list(c),prefix=list(p),mask=m,order=o) for (c,p,m),o in sorted(table.items())])
    totals=[{k:{a:Counter() for a in ARMS} for k in ("all",)+KINDS} for _ in range(REPEATS)]
    for seed in SEEDS:
        for kind in KINDS:
            rows,root,cutoff=prev.fixture(seed,kind)
            for rep in range(REPEATS):
                r=run_case(rows,root,cutoff,rules,table,seed+sum(map(ord,kind)),rep)
                for k in ("all",kind):
                    for a in ARMS:totals[rep][k][a].update(r[a])
    # Timing uses medians of paired aggregate rounds; all deterministic counts identical.
    summary={k:{a:{m:median([r[k][a][m] for r in totals]) for m in sorted(set().union(*(set(r[k][a]) for r in totals)))}
               for a in ARMS} for k in ("all",)+KINDS}
    a=summary["all"];z=a["bounded"];b=a["typed"];o=a["context"];u=a["unguided"]
    gate=dict(exact=True,abstention=True,compiled_parity=True,
        bounded_switch=z["switches"]>0 and z["switch_after_budget"]>0,
        full_inspections=z["inspections"]==b["inspections"],
        first_inspections=z["first"]<=.8*b["first"],
        charged_first_work=z["first_work"]<=.95*b["first_work"],
        first_latency=z["first_ns"]<=.95*b["first_ns"],
        improvement_over_context=z["first_work"]<=.95*o["first_work"],
        improvement_over_unguided=z["first_work"]<=.95*u["first_work"],
        shift_no_regression=all(summary[k]["bounded"]["first_work"]<=1.1*summary[k]["typed"]["first_work"] for k in ("shifted","unknown")))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        skill_sha256=sha256(raw).hexdigest(),compiled_sha256=sha256(encoded).hexdigest(),compiled_rules=len(table),
        compiled_bytes=len(encoded),compile_ns=compile_ns,guide_budget=GUIDE_BUDGET,cases=len(SEEDS)*len(KINDS),
        checkpoints=len(SEEDS)*len(KINDS)*len(CAPS),repeats=REPEATS,summary=summary,
        rounds=[r["all"] for r in totals],gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

