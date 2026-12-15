"""M15.4: interleaved guided and baseline DFS with exact shared transition ledger.
The learned lane is bounded; baseline exhaustion alone certifies completion.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json
from . import bounded_guidance_gate as prev
from . import contextual_navigation_skill_gate as ctx
from .latest_slot_recovery_gate import core,projection
from .variable_route_discovery_gate import reference,proof_valid,TRANSIT,TERMINAL,status
from .typed_endpoint_discovery_gate import reference_active
from .budgeted_route_discovery_gate import LIMIT

PROTOCOL="mcn-cooperative-guidance-v1"
SEEDS=tuple(range(154201,154207))
KINDS=ctx.KINDS
CAPS=ctx.CAPS
ARMS=("typed","bounded","cooperative","unguided_pair")
REPEATS=3
GUIDE_BUDGET=8
WORK=prev.WORK+("ledger_lookups","ledger_writes","replays","lane_checks","frame_pops","frame_pushes")

class Cooperative(prev.Nav):
    def __init__(self,edges,root,mode,rules,table):
        super().__init__(edges,root,"compiled" if mode=="cooperative" else "typed",rules,table)
        self.variant=mode;self.baseline=self.frames
        self.guide=[[root,(root,),(),(),None,0]]
        self.ledger={};self.turn=0;self.guide_done=False;self.guide_attempts=0
        self.m["ledger_peak"]=0
    def work(self):return sum(self.m[k] for k in WORK)
    def ready(self,frames):
        while frames:
            node,nodes,ids,prefix,es,i=frames[-1]
            if len(ids)>=LIMIT or (es is None and not self.adj[node]) or (es is not None and i>=len(es)):
                frames.pop();self.m["frame_pops"]+=1
            else:return True
        return False
    def step(self,frames,guided):
        node,nodes,ids,prefix,es,i=frames[-1]
        self.mode="compiled" if guided and self.variant=="cooperative" else "typed"
        if es is None:es=self.order(node,prefix);frames[-1][4]=es
        edge=es[i];frames[-1][5]+=1;key=(ids,edge.evidence_id)
        self.m["ledger_lookups"]+=1
        fresh=key not in self.ledger
        if fresh:
            self.m["inspections"]+=1
            # Transition calculated exactly once for a path occurrence, not merely an edge ID.
            if edge.object in nodes:transition=("reject",None)
            else:
                path=ids+(edge.evidence_id,);pp=prefix+(edge.predicate,)
                if edge.predicate==TERMINAL:transition=("proof",(edge.object,path))
                elif edge.predicate in TRANSIT and len(path)<LIMIT:
                    transition=("descend",(edge.object,nodes+(edge.object,),path,pp))
                else:transition=("reject",None)
            self.ledger[key]=transition;self.m["ledger_writes"]+=1
            self.m["ledger_peak"]=max(self.m["ledger_peak"],len(self.ledger))
        else:
            transition=self.ledger[key];self.m["replays"]+=1
        kind,value=transition
        if kind=="proof":
            self.proofs.add(value)
            if self.first is None:self.first=self.m["inspections"];self.first_work=self.work()
            if self.ambiguity is None and len({v for v,_ in self.proofs})>=2:self.ambiguity=self.m["inspections"]
        elif kind=="descend":frames.append([*value,None,0]);self.m["frame_pushes"]+=1
        if guided:self.guide_attempts+=1;self.m["guide_attempts"]+=1
        return int(fresh)
    def advance(self,budget):
        t=perf_counter_ns();count=0
        while self.ready(self.baseline):
            if count>=budget:break
            self.m["lane_checks"]+=1
            # Baseline gets the first turn, then at least every other turn.
            use_guide=not self.guide_done and self.turn%2==1
            if use_guide and not self.ready(self.guide):
                self.guide_done=True;use_guide=False
            before=self.first
            count+=self.step(self.guide if use_guide else self.baseline,use_guide)
            if before is None and self.first is not None:self.first_ns=self.elapsed+perf_counter_ns()-t
            if not self.guide_done and (self.first is not None or self.guide_attempts>=GUIDE_BUDGET):
                self.guide_done=True;self.guide.clear()
                self.m["guide_stop_witness" if self.first is not None else "guide_stop_budget"]+=1
            self.turn+=1
        self.elapsed+=perf_counter_ns()-t
        complete=not self.baseline
        assert self.guide_attempts<=GUIDE_BUDGET
        return dict(proofs=frozenset(self.proofs),complete=complete,outcome="ambiguous" if status(self.proofs)=="ambiguous" else status(self.proofs) if complete else "incomplete")

def run_case(rows,root,cutoff,rules,table,seed,rep):
    ref=reference(rows,root,cutoff,TRANSIT,TERMINAL,LIMIT);expected=status(ref)
    admitted={r["id"]:r for r in reference_active(rows,cutoff)};edges=projection(core(rows))
    assert {e.evidence_id for e in edges}==set(admitted)
    result={};order=list(ARMS);Random(seed*101+rep).shuffle(order)
    for arm in order:
        t=perf_counter_ns()
        x=Cooperative(edges,root,arm,rules,table) if arm in ("cooperative","unguided_pair") else prev.Nav(edges,root,arm,rules,table)
        x.elapsed=perf_counter_ns()-t;last=0
        for cap in CAPS:
            p=x.advance(cap-last);last=cap
            assert x.m["inspections"]<=cap and p["proofs"]<=ref
            assert all(proof_valid(q,admitted,root,TRANSIT,TERMINAL,LIMIT) for q in p["proofs"])
            assert p["outcome"] in ("incomplete",expected)
            if p["complete"]:assert p["proofs"]==ref
        assert p["complete"] and p["proofs"]==ref
        assert (x.first is not None)==bool(ref)
        if arm in ("cooperative","unguided_pair"):
            assert len(x.ledger)==x.m["inspections"]==x.m["ledger_writes"]
            assert x.m["ledger_lookups"]==x.m["inspections"]+x.m["replays"]
        result[arm]=dict(x.m,first=x.first or 0,first_work=x.first_work or 0,first_ns=x.first_ns or 0,
            total_work=x.work(),elapsed_ns=x.elapsed,ambiguity=x.ambiguity or 0,positive=int(bool(ref)))
    assert len({v["inspections"] for v in result.values()})==1
    b=result["typed"];z=result["cooperative"];u=result["unguided_pair"]
    assert u["first"]==b["first"]
    # The baseline's own DFS order is never altered; at most eight additional
    # unique transitions from guide before baseline first witness.
    if ref:assert z["first"]<=b["first"]+GUIDE_BUDGET
    return result

def main():
    raw=Path(__file__).with_name("m15_2_frozen_contextual_skill.json").read_bytes();skill=json.loads(raw)
    assert not set(skill["training_seeds"])&set(SEEDS)
    rules=ctx.priority_rules(skill);table=prev.compile_skill(skill)
    totals=[{k:{a:Counter() for a in ARMS} for k in ("all",)+KINDS} for _ in range(REPEATS)]
    regret=[];raw_cases=[]
    for seed in SEEDS:
        for kind in KINDS:
            rows,root,cutoff=ctx.fixture(seed,kind)
            for rep in range(REPEATS):
                r=run_case(rows,root,cutoff,rules,table,seed+sum(map(ord,kind)),rep)
                for k in ("all",kind):
                    for a in ARMS:totals[rep][k][a].update(r[a])
                if rep==0:
                    raw_cases.append(dict(seed=seed,kind=kind,arms=r))
                    if r["typed"]["positive"]:regret.append(r["cooperative"]["first"]-r["typed"]["first"])
    summary={k:{a:{m:median([r[k][a][m] for r in totals]) for m in sorted(set().union(*(set(r[k][a]) for r in totals)))}
               for a in ARMS} for k in ("all",)+KINDS}
    a=summary["all"];z=a["cooperative"];b=a["typed"];o=a["bounded"];u=a["unguided_pair"]
    gate=dict(exact=True,abstention=True,no_duplicate_transition=True,
        bounded_regret=max(regret)<=GUIDE_BUDGET,full_inspections=z["inspections"]==b["inspections"],
        first_inspections=z["first"]<=.8*b["first"],
        charged_first_work=z["first_work"]<=.95*b["first_work"],
        first_latency=z["first_ns"]<=.95*b["first_ns"],
        improvement_over_bounded=z["first_work"]<=.95*o["first_work"],
        improvement_over_unguided=z["first_work"]<=.95*u["first_work"],
        shift_no_regression=all(summary[k]["cooperative"]["first_work"]<=1.1*summary[k]["typed"]["first_work"] for k in ("shifted","unknown")))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        skill_sha256=sha256(raw).hexdigest(),guide_budget=GUIDE_BUDGET,cases=len(SEEDS)*len(KINDS),
        checkpoints=len(SEEDS)*len(KINDS)*len(CAPS),repeats=REPEATS,summary=summary,
        rounds=[r["all"] for r in totals],case_rows=raw_cases,regret=dict(max=max(regret),min=min(regret),positive=sum(x>0 for x in regret),n=len(regret)),
        gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

