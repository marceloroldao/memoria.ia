"""M16.2: topology-only compiled decomposition, reused across live evidence changes."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
from random import Random
from time import perf_counter_ns
import json
from . import hierarchical_decomposition_gate as prev
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .compositional_procedures_gate import Meter,Exhausted

PROTOCOL="mcn-compiled-decomposition-v1"
SEEDS=tuple(range(162101,162107))
KINDS=prev.KINDS
ARMS=("global","components","recursive","compiled")
CAPS=prev.CAPS
REPEATS=3

class PlanSlot:
    """Private single-goal slot; exact ordered topology, never a result cache."""
    def __init__(self):
        self.key=None;self.node=None
    def get(self,n,edges,m):
        # Exact equality, not a hash or approximate match. Predicates and ordered
        # edge positions are included because the program addresses edge slots.
        m.charge("key_checks")
        for _ in range(n):m.charge("key_vertices")
        for _ in edges:m.charge("key_edges")
        key=(n,tuple(tuple(e) for e in edges))
        if self.key==key:
            m.charge("plan_hits");return self.node
        m.charge("plan_misses")
        if self.key is not None:m.charge("plan_invalidations")
        node=prev.plan(tuple(range(n)),tuple(range(len(edges))),edges,"separator",m)
        # Publish only after successful compilation, not on budget exhaustion.
        self.key=key;self.node=node
        return node

def solve(parts,edges,ix,mode,slot,cap=None):
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped]
        for p in parts:
            for _ in p:m.charge("input_proofs")
        if mode=="compiled":p=slot.get(len(ds),edges,m)
        else:p=prev.plan(tuple(range(len(ds))),tuple(range(len(edges))),edges,
                         "separator" if mode=="recursive" else mode,m)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        bindings=prev.execute(p,ds,edges,ix,{},m);out={}
        for a in bindings:
            key=tuple(v for _,v in a)
            assert len(key)==len(ds) and key not in out
            factors=[]
            for i,v in enumerate(key):
                m.charge("witness_reads");factors.append(set(grouped[i][v]))
            for i,j,pred in edges:
                m.charge("witness_reads");ws=ix.get((pred,key[i]),{}).get(key[j]);assert ws
                factors.append(set(ws))
            m.charge("result_emissions");out[key]=tuple(factors)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,
            ns=perf_counter_ns()-t,bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values()))
    except Exhausted:return {},False,dict(m.m,work=m.total)

def main():
    totals=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};audit=Counter();records=[]
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=prev.fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            # Append one later observation to an existing terminal slot. Rebuild
            # all evidence indexes, never preserve binding/proof output.
            eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,na,nr,nt=prepare(changed,roots,edges)
            # Goal edge permutation followed by a genuine new constraint.
            perm=list(reversed(range(len(edges))));reordered=[edges[k] for k in perm]
            modified=reordered+[(0,len(roots)-1,"located_at")]
            mi,ma,mr,mt=prepare(changed,roots,modified)
            _,_,_,rt=prepare(changed,roots,reordered)
            scenarios=[("original",ix,adj,refs,truth,edges),("updated",ni,na,nr,nt,edges),
                       ("reordered",ni,na,nr,rt,reordered),("modified",mi,ma,mr,mt,modified)]
            for rep in range(REPEATS):
                slot=PlanSlot()
                for phase,index,adjacency,full,expected_full,goal in scenarios:
                    ex=[SharedExplorer(adjacency,r) for r in roots];last=0
                    caps=CAPS if phase in ("original","updated") else (1024,)
                    for cap in caps:
                        packets=[x.advance(cap-last) for x in ex];last=cap
                        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
                        expected=partial_truth(expected_full,parts);res={}
                        if rep==0:assert resolve(parts,goal,index)[0]==expected
                        order=list(ARMS);Random(seed*31+cap+rep+sum(map(ord,phase))).shuffle(order)
                        for a in order:
                            out,ok,m=solve(parts,goal,index,a,slot);assert ok and out==expected
                            assert status(out,complete) in ("incomplete",status(expected_full,True))
                            if complete:assert out==expected_full
                            res[a]=m;totals[rep][a].update(m)
                        if rep==0:
                            audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                            for a in ARMS:strata[kind][a].update(res[a])
                            records.append(dict(seed=seed,kind=kind,phase=phase,cap=cap,complete=complete,arms=res))
                    assert complete and parts==full
                if rep==0:
                    audit["cases"]+=1;audit["snapshot_changes"]+=1
                    audit["changed_result"]+=int(nt!=truth)
                    audit["topology_changes"]+=2
                    audit["final_bindings"]+=len(truth);audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                    # Cold compile exhaustion must not publish a partial plan.
                    cold=PlanSlot();out,ok,m=solve(refs,edges,ix,"compiled",cold,1)
                    assert not ok and not out and cold.key is None and cold.node is None
                    audit["cold_budget_reject"]+=1
                    # Existing plan must survive a failed recompile on a new graph.
                    live=PlanSlot();out,ok,_=solve(refs,edges,ix,"compiled",live);assert ok and out==truth
                    oldkey,oldnode=live.key,live.node
                    # Budget after input grouping and exact key accounting, before plan construction.
                    budget=sum(map(len,nr))+len(roots)+len(modified)+3
                    out,ok,m=solve(nr,modified,mi,"compiled",live,budget)
                    assert not ok and not out and live.key==oldkey and live.node is oldnode
                    audit["failed_recompile_reject"]+=1
                    out,ok,_=solve(refs,edges,ix,"compiled",live);assert ok and out==truth
                    audit["old_plan_recovery"]+=1
    summary={a:{k:median([r[a][k] for r in totals]) for k in sorted(set().union(*(set(r[a]) for r in totals)))} for a in ARMS}
    z=summary["compiled"];g=summary["global"];c=summary["recursive"]
    gate=dict(exact=True,abstention=True,snapshot_reuse=True,topology_invalidation=True,atomic_publication=True,
        hits=z["plan_hits"]==len(SEEDS)*len(KINDS)*9,misses=z["plan_misses"]==len(SEEDS)*len(KINDS)*3,
        planning_gain=z["plan_work"]<=.5*c["plan_work"],
        work_vs_recursive=z["work"]<=.95*c["work"],work_vs_global=z["work"]<=.95*g["work"],
        latency_vs_recursive=z["ns"]<=.95*c["ns"],latency_vs_global=z["ns"]<=.95*g["ns"],
        stratum_no_regression=all(v["compiled"]["work"]<=1.1*v["global"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        audit=dict(audit),summary=summary,strata=strata,rounds=totals,records=records,repeats=REPEATS,
        gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

