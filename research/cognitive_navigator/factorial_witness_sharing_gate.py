"""M14.18: factorial navigation x evidence representation."""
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
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-factorial-witness-sharing-v1"
SEEDS=(141803,141817)
CAPS=(4,1024)
MODES=("static_copy","static_share","unified_copy","unified_share")
REPEATS=3
def factorial(parts,edges,ix,arcs,counts,advanced,share):
    ds=[groups(p) for p in parts];n=len(ds)
    incident=[[] for _ in ds]
    for k,(i,j,p) in enumerate(edges):
        incident[i].append(k);incident[j].append(k)
    order=sorted(range(n),key=lambda v:(len(ds[v]),-len(incident[v]),v))
    rank={v:i for i,v in enumerate(order)}
    m=dict(candidate_checks=0,constraint_probes=0,search_states=0,
           planning_checks=0,index_probes=0,target_visits=0,
           material_slots=0,material_members=0,factor_allocations=0,cache_lookups=0)
    assign={};out={};providers={};cache={}
    binding=[None]*n;factors=[None]*(n+len(edges))
    if advanced:m["planning_checks"]+=2*len(edges)
    for v in order:
        hint=None
        if advanced:
            m["planning_checks"]+=1
            if len(ds[v])>=3:
                for k in incident[v]:
                    m["planning_checks"]+=1
                    i,j,p=edges[k];u=j if i==v else i
                    if rank[u]>=rank[v] or not ds[u]:continue
                    if 2*counts[k]<=len(ds[u])*len(ds[v]):
                        hint=(u,arcs[2*k+int(u==j)][2]);break
        if hint is not None:
            u,support=hint
            def candidates(v=v,u=u,support=support):
                m["index_probes"]+=1
                targets=support.get(assign[u],())
                m["target_visits"]+=len(targets)
                return sorted(x for x in targets if x in ds[v])
            providers[v]=candidates
        else:
            providers[v]=lambda v=v:sorted(ds[v])
    def materialize():
        result=[]
        for fs in factors:
            m["material_slots"]+=1
            if share:
                m["cache_lookups"]+=1
                ident=id(fs);frozen=cache.get(ident)
                if frozen is None:
                    frozen=frozenset(fs);cache[ident]=frozen
                    m["material_members"]+=len(fs);m["factor_allocations"]+=1
                result.append(frozen)
            else:
                m["material_members"]+=len(fs);m["factor_allocations"]+=1
                result.append(set(fs))
        return tuple(result)
    def visit(depth):
        m["search_states"]+=1
        if depth==n:
            out[tuple(binding)]=materialize();return
        v=order[depth]
        for value in providers[v]():
            m["candidate_checks"]+=1;assign[v]=value
            binding[v]=value;factors[v]=ds[v][value]
            for k in incident[v]:
                i,j,p=edges[k]
                if i not in assign or j not in assign:continue
                m["constraint_probes"]+=1
                ws=ix.get((p,assign[i]),{}).get(assign[j])
                if not ws:break
                factors[n+k]=ws
            else:visit(depth+1)
            del assign[v]
    visit(0)
    return out,m

def run(mode,parts,edges,ix):
    # Common propagation deliberately identical in all factorial arms.
    filtered,pm,arcs,counts,_=prune_metadata(parts,edges,ix)
    out,c=factorial(filtered,edges,ix,arcs,counts,mode.startswith("unified"),mode.endswith("share"))
    c["propagation"]=sum(pm[k] for k in PROP_KEYS)
    return out,c

def encode(out):
    return json.dumps([[list(k),[sorted([list(v) if isinstance(v,tuple) else v for v in f]) for f in fs]]
                       for k,fs in sorted(out.items())],separators=(",",":"))
def decode(payload):
    return {tuple(k):tuple(frozenset(tuple(v) if isinstance(v,list) else v for v in f) for f in fs)
            for k,fs in json.loads(payload)}

def compatibility(out,base):
    assert all(isinstance(f,frozenset) for fs in out.values() for f in fs)
    blob=encode(out)
    assert blob==encode(base) and decode(blob)==base
    if out:
        key=next(iter(out)); original=out[key][0]
        try:original.add("mutation-probe")
        except AttributeError:pass
        else:raise AssertionError("mutable factor")
        adapter={k:tuple(set(f) for f in fs) for k,fs in out.items()}
        adapter[key][0].add(("mutation-probe",))
        assert out==base and ("mutation-probe",) not in original
        assert sum(("mutation-probe",) in f for fs in adapter.values() for f in fs)==1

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
        base,cost=run("static_copy",parts,edges,ix)
        prior,_=search(prune(parts,edges,ix)[0],edges,ix,False)
        assert prior==base
        assert expand(base)==partial and status(base,complete) in ("incomplete",status(expected,True))
        if complete:assert expand(base)==full
        # Warm all implementations, validate identical factorized witnesses and counts.
        counters={}
        for mode in MODES:
            result,c=run(mode,parts,edges,ix);assert result==base;counters[mode]=c
            if mode.endswith("share"):compatibility(result,base)
            del result
        metrics={m:dict(wall=[],cpu=[],counts=counters[m]) for m in MODES}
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
        s[mode]=dict(counts={k:sum(x["counts"][k] for x in ms) for k in ms[0]["counts"]},wall_round_ns=wall,cpu_round_ns=cpu,
                     wall_median_ns=median(wall),cpu_median_ns=median(cpu),
                     peak_max_bytes=max(x["peak"] for x in ms),
                     peak_median_bytes=median([x["peak"] for x in ms]))
    s["effects"]={}
    for nav in ("static","unified"):
        a=s[nav+"_copy"];z=s[nav+"_share"]
        s["effects"][nav]=dict(wall=z["wall_median_ns"]/a["wall_median_ns"],peak=z["peak_max_bytes"]/a["peak_max_bytes"],
            allocations=z["counts"]["factor_allocations"]/max(1,a["counts"]["factor_allocations"]))
        for k in ("candidate_checks","constraint_probes","search_states","material_slots"):
            assert a["counts"][k]==z["counts"][k]
    for representation in ("copy","share"):
        s["effects"]["navigation_"+representation]=s["unified_"+representation]["wall_median_ns"]/s["static_"+representation]["wall_median_ns"]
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
    # Frozen gates for representation, not promotion into stable MCN.
    gate=dict(correctness=True,serialization=True,mutation_isolation=True,
        allocations=all(s["all"]["effects"][nav]["allocations"]<=.5 for nav in ("static","unified")),
        aggregate_wall=all(s["all"]["effects"][nav]["wall"]<=.95 for nav in ("static","unified")),
        stratum_wall=all(s[k]["effects"][nav]["wall"]<=1.02 for k in ("wide","random") for nav in ("static","unified")),
        stratum_peak=all(s[k]["effects"][nav]["peak"]<=1.05 for k in ("wide","random") for nav in ("static","unified")))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        python=platform.python_version(),machine=platform.machine(),provider_calls=0,cases=i,
        exact_checkpoints=len(rows),unsafe=0,repeats=REPEATS,summary=s,gate=gate,representation_gate=all(gate.values()),rows=rows),sort_keys=True))
if __name__=="__main__":main()
