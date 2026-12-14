"""M14.16: frozen resource crossover; timing separate from Python allocation tracing."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns, process_time_ns
import gc,json,platform,tracemalloc
from .unified_search_gate import unified
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS,PROFILES
from .conservative_abstention_gate import prune_metadata
from .reused_ac3_support_gate import reuse_search,PROP_KEYS
from .lazy_indexed_selection_gate import search,work
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import build_index,expand,independent,status
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-resource-crossover-v1"
SEEDS=(141607,141619)
CAPS=(4,1024)
MODES=("static","reuse","unified")
REPEATS=3
# Promotion criterion, frozen before measurement:
# exact evidence; aggregate median paired-round wall <=0.95 static;
# each stratum <=1.02 static; max traced incremental peak <=1.05 static
# in each stratum; total charged work <= both static and reuse.
def run(mode,parts,edges,ix):
    if mode=="static":
        filtered,pm=prune(parts,edges,ix)
        out,c=search(filtered,edges,ix,False)
    else:
        filtered,pm,arcs,counts,_=prune_metadata(parts,edges,ix)
        out,c=(reuse_search if mode=="reuse" else unified)(filtered,edges,ix,arcs,counts)
    return out,work(c)+sum(pm[k] for k in PROP_KEYS)

def case(rows,roots,edges,seed,kind,case_id):
    active=projection(core(rows));adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    ref=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records)
    expected={key for key,_ in full}
    exs=[SharedExplorer(adj,s) for s in roots]
    prev=0;outrows=[]
    for cap in CAPS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(len(roots)))}
        base,cost=run("static",parts,edges,ix)
        assert expand(base)==partial and status(base,complete) in ("incomplete",status(expected,True))
        if complete:assert expand(base)==full
        # Warm all implementations, validate identical factorized witnesses and counts.
        counters={}
        for mode in MODES:
            result,c=run(mode,parts,edges,ix);assert result==base;counters[mode]=c
            del result
        metrics={m:dict(wall=[],cpu=[],work=counters[m]) for m in MODES}
        rng=Random(seed*1000003+case_id*97+cap)
        gc.collect()
        enabled=gc.isenabled();gc.disable()
        try:
            for rep in range(REPEATS):
                order=list(MODES);rng.shuffle(order)
                for mode in order:
                    t=perf_counter_ns();p=process_time_ns()
                    result,c=run(mode,parts,edges,ix)
                    cpu=process_time_ns()-p;wall=perf_counter_ns()-t
                    assert result==base and c==counters[mode]
                    metrics[mode]["wall"].append(wall);metrics[mode]["cpu"].append(cpu)
                    del result
        finally:
            if enabled:gc.enable()
        # Separate tracing pass: incremental Python allocations, not process RSS.
        order=list(MODES);rng.shuffle(order)
        for mode in order:
            gc.collect();tracemalloc.start()
            try:
                start,_=tracemalloc.get_traced_memory();tracemalloc.reset_peak()
                result,c=run(mode,parts,edges,ix)
                _,peak=tracemalloc.get_traced_memory()
            finally:tracemalloc.stop()
            assert result==base and c==counters[mode]
            metrics[mode]["peak"]=max(0,peak-start)
            del result
        outrows.append(dict(case=case_id,seed=seed,kind=kind,cap=cap,complete=complete,bindings=len(base),metrics=metrics))
    assert complete and set(base)==expected and [x.proofs for x in exs]==ref
    return outrows

def summary(rows):
    s={}
    for mode in MODES:
        ms=[r["metrics"][mode] for r in rows]
        wall=[sum(x["wall"][i] for x in ms) for i in range(REPEATS)]
        cpu=[sum(x["cpu"][i] for x in ms) for i in range(REPEATS)]
        s[mode]=dict(work=sum(x["work"] for x in ms),wall_round_ns=wall,cpu_round_ns=cpu,
                     wall_median_ns=median(wall),cpu_median_ns=median(cpu),
                     peak_max_bytes=max(x["peak"] for x in ms),
                     peak_median_bytes=median([x["peak"] for x in ms]))
    base=s["static"];alt=s["unified"]
    s["ratios"]=dict(wall=alt["wall_median_ns"]/base["wall_median_ns"],
                     cpu=alt["cpu_median_ns"]/base["cpu_median_ns"],
                     peak=alt["peak_max_bytes"]/base["peak_max_bytes"],
                     work=alt["work"]/base["work"])
    return s

def main():
    rows=[];i=0
    for seed in SEEDS:
        for n in (3,4):
            for w in (4,8):
                for kind in WIDE_KINDS:
                    i+=1;rows+=case(*wide_fixture(seed,n,w,kind),seed,kind,i)
            for profile in PROFILES:
                for kind in KINDS:
                    i+=1;rows+=case(*random_fixture(seed,n,profile,kind),seed,kind,i)
    assert i==88 and len(rows)==176
    strata={"all":rows,"wide":[r for r in rows if r["kind"] in WIDE_KINDS],
            "random":[r for r in rows if r["kind"] in KINDS]}
    s={k:summary(v) for k,v in strata.items()}
    a=s["all"]
    gate=dict(correctness=True,aggregate_wall=a["ratios"]["wall"]<=.95,
        stratum_wall=all(s[k]["ratios"]["wall"]<=1.02 for k in ("wide","random")),
        stratum_peak=all(s[k]["ratios"]["peak"]<=1.05 for k in ("wide","random")),
        work=a["unified"]["work"]<=min(a["static"]["work"],a["reuse"]["work"]))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        python=platform.python_version(),machine=platform.machine(),provider_calls=0,cases=i,
        exact_checkpoints=len(rows),unsafe=0,repeats=REPEATS,summary=s,gate=gate,promote=all(gate.values()),rows=rows),sort_keys=True))
if __name__=="__main__":main()
