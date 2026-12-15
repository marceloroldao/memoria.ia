"""M15.9: learned selection of exact multivariable graph search procedures."""
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from hashlib import sha256
from statistics import median
from time import perf_counter_ns
from random import Random
import json,sys
from .generic_constraint_graph_gate import build_index,resolve,status
from .generic_domain_propagation_gate import prune
from .local_support_selection_gate import random_fixture,wide_fixture
from .generic_constraint_graph_gate import fixture as simple_fixture
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active
from .budgeted_route_discovery_gate import LIMIT
from .global_conjunctive_budget_gate import CUTOFF
PROTOCOL="mcn-multivariable-strategy-v1"
TRAIN=tuple(range(159101,159107))
TEST=tuple(range(159201,159207))
KINDS=("sparse_planted","mixed_density","dense_random","frustrated_cycle","disconnected_irregular")
VARIANTS=("wide_parallel","wide_asymmetric","conflict","historical","convergent")
ARMS=("static","ac3","frontier","learned")
REPEATS=3
CAPS=(4,16,64,256,1024)
SEARCH_KEYS=("candidate_checks","constraint_probes","search_states","domain_entries","incidences")
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()

def fixture(seed,n,kind):
    if kind in KINDS:return random_fixture(seed,n,"wide" if seed%2 else "narrow",kind)
    if kind.startswith("wide_"):return wide_fixture(seed,n,4,kind)
    return simple_fixture(seed,n,3,kind)

def prepare(rows,roots,edges):
    active=projection(core(rows));admitted=reference_active(rows,CUTOFF)
    assert {e.evidence_id for e in active}=={r["id"] for r in admitted}
    ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    refs=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    # Independent oracle: Cartesian assignments, scan admitted rows for each constraint.
    # Factorize only after validating every binding and every witness.
    ds=[groups(p) for p in refs];truth={}
    for key in product(*(sorted(d) for d in ds)):
        factors=[set(ds[i][x]) for i,x in enumerate(key)]
        for i,j,p in edges:
            ws={r["id"] for r in admitted if (r["subject"],r["predicate"],r["object"])==(key[i],p,key[j])}
            if not ws:break
            factors.append(ws)
        else:truth[key]=tuple(factors)
    return ix,adj,refs,truth

def feature(parts,edges,ix):
    ds=[groups(p) for p in parts];m=Counter(feature_proof_reads=sum(map(len,parts)),feature_edge_reads=len(edges))
    num=den=0
    for i,j,p in edges:
        den+=len(ds[i])*len(ds[j])
        for x in ds[i]:
            m["feature_index_reads"]+=1
            # Upper bound on density; counts targets outside the domain as well.
            num+=min(len(ds[j]),len(ix.get((p,x),{})))
    density="low" if 3*num<=den else "high" if 3*num>=2*den else "mid"
    shape="wide" if max(map(len,ds))>=5 else "narrow"
    m["feature_domain_reads"]+=len(ds)
    m["strategy_reads"]+=1
    return (shape,density),m

def frontier(parts,edges,ix):
    ds=[groups(p) for p in parts];n=len(ds);incident=[[] for _ in ds];neighbors=[set() for _ in ds]
    m=Counter(domain_entries=sum(map(len,ds)),incidences=2*len(edges),planning_checks=2*len(edges))
    for k,(i,j,p) in enumerate(edges):
        incident[i].append(k);incident[j].append(k);neighbors[i].add(j);neighbors[j].add(i)
    remaining=set(range(n));chosen=set();order=[]
    while remaining:
        def rank(v):
            m["planning_checks"]+=1+len(neighbors[v])
            connected=len(neighbors[v]&chosen)
            return (not connected,len(ds[v]),-connected,-len(incident[v]),v)
        v=min(remaining,key=rank);remaining.remove(v);chosen.add(v);order.append(v)
    assign={};witness={};out={}
    def visit(depth):
        m["search_states"]+=1
        if depth==n:
            key=tuple(assign[i] for i in range(n))
            out[key]=tuple(set(ds[v][key[v]]) for v in range(n))+tuple(set(witness[k]) for k in range(len(edges)))
            return
        v=order[depth]
        for value in sorted(ds[v]):
            m["candidate_checks"]+=1;assign[v]=value;added=[]
            for k in incident[v]:
                i,j,p=edges[k]
                if i not in assign or j not in assign:continue
                m["constraint_probes"]+=1
                ws=ix.get((p,assign[i]),{}).get(assign[j])
                if not ws:break
                witness[k]=ws;added.append(k)
            else:visit(depth+1)
            for k in added:del witness[k]
            del assign[v]
    visit(0)
    return out,m

def solve(parts,edges,ix,arm,learned,complete):
    t=perf_counter_ns();m=Counter();choice=arm;used=0
    if arm=="learned":
        if complete:
            key,f=feature(parts,edges,ix);m.update(f);choice=learned.get(key,"static");used=int(key in learned)
        else:choice="static";m["partial_fallback"]+=1
    plan_work=sum(m.values());plan_ns=perf_counter_ns()-t
    if choice=="ac3":
        filtered,pm=prune(parts,edges,ix);out,c=resolve(filtered,edges,ix)
        # Removed and support_pairs are diagnostics, not additional operations.
        for k,v in pm.items():
            if k not in ("removed","support_pairs"):m["prop_"+k]+=v
    elif choice=="frontier":out,c=frontier(parts,edges,ix)
    else:out,c=resolve(parts,edges,ix)
    for k,v in c.items():
        if k in SEARCH_KEYS or k=="planning_checks":m[k]+=v
    m["input_proof_reads"]+=sum(map(len,parts))
    m["output_factor_reads"]+=sum(sum(map(len,fs)) for fs in out.values())
    return out,dict(m,work=sum(m.values()),plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
                    bindings=len(out),witness_factors=sum(sum(map(len,fs)) for fs in out.values()),
                    used_rule=used,chosen_static=int(choice=="static"),chosen_ac3=int(choice=="ac3"),chosen_frontier=int(choice=="frontier"))

def train():
    costs=defaultdict(Counter);overhead=Counter();episodes=Counter();audit=Counter();records=[]
    for seed in TRAIN:
        for n in (3,4):
            for kind in KINDS:
                rows,roots,edges=fixture(seed,n,kind);ix,_,parts,truth=prepare(rows,roots,edges)
                key,f=feature(parts,edges,ix);measured={}
                for arm in ARMS[:-1]:
                    out,m=solve(parts,edges,ix,arm,{},True);assert out==truth
                    costs[key][arm]+=m["work"];measured[arm]=m["work"];audit["verified_plans"]+=1
                overhead[key]+=sum(f.values());episodes[key]+=1;audit["episodes"]+=1
                audit["different_costs"]+=len(set(measured.values()))>1
                records.append(dict(seed=seed,n=n,kind=kind,context=key,cost=measured))
    rules=[]
    for k,c in sorted(costs.items()):
        winner=min(ARMS[:-1],key=lambda a:(c[a],ARMS.index(a)))
        # If feature overhead consumes the benefit, retain static fallback.
        if c[winner]+overhead[k]>=c["static"]:winner="static"
        rules.append(dict(context=list(k),episodes=episodes[k],costs=dict(c),feature_work=overhead[k],strategy=winner))
    return dict(v=1,training=list(TRAIN),rules=rules,precondition="complete typed route domains and binary constraint graph",
                postcondition="exact ordered binding and witness-factor equality"),dict(audit),records

def partial_truth(full,parts):
    out={}
    for key,fs in full.items():
        restricted=tuple({p for p in fs[i] if (key[i],p) in part} for i,part in enumerate(parts))
        if all(restricted):out[key]=restricted+fs[len(parts):]
    return out

def test(skill):
    assert not set(skill["training"])&set(TEST)
    learned={tuple(r["context"]):r["strategy"] for r in skill["rules"]}
    specs=[(s,3+s%3,k) for s in TEST for k in KINDS+VARIANTS]
    audit=Counter();tot=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata=defaultdict(lambda:{a:Counter() for a in ARMS});records=[]
    for seed,n,kind in specs:
        rows,roots,edges=fixture(seed,n,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
        for rep in range(REPEATS):
            ex=[SharedExplorer(adj,r) for r in roots];last=0
            for cap in CAPS:
                packets=[x.advance(cap-last) for x in ex];last=cap
                parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
                expected=partial_truth(truth,parts);res={}
                order=list(ARMS);Random(seed*101+cap+rep).shuffle(order)
                for a in order:
                    out,m=solve(parts,edges,ix,a,learned,complete)
                    assert out==expected and status(out,complete) in ("incomplete",status(truth,True))
                    if complete:assert out==truth
                    res[a]=m;tot[rep][a].update(m)
                if rep==0:
                    audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                    for a in ARMS:strata[kind][a].update(res[a])
                    records.append(dict(seed=seed,n=n,kind=kind,cap=cap,complete=complete,arms=res))
            assert complete and parts==refs
            if rep==0:
                audit["cases"]+=1;audit["positive"]+=bool(truth);audit["ambiguous"]+=len(truth)>1
                audit["final_bindings"]+=len(truth)
                audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                out,_=solve(refs,edges,ix,"learned",{},True);assert out==truth;audit["empty_library"]+=1
                perm=list(reversed(range(len(edges))))
                out,_=solve(refs,[edges[k] for k in perm],ix,"learned",learned,True)
                restored={key:fs[:n]+tuple(fs[n+perm.index(k)] for k in range(len(edges))) for key,fs in out.items()}
                assert restored==truth;audit["reordered"]+=1
                if truth:
                    key=min(truth);eid=min(truth[key][0])[-1];old=next(r for r in rows if r["id"]==eid)
                    amended=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                    ni,_,nr,nt=prepare(amended,roots,edges);assert nt!=truth
                    out,_=solve(nr,edges,ni,"learned",learned,True);assert out==nt;audit["updates"]+=1
    summary={a:{k:median([r[a][k] for r in tot]) for k in sorted(set().union(*(set(r[a]) for r in tot)))} for a in ARMS}
    z=summary["learned"];best=min(ARMS[:-1],key=lambda a:summary[a]["work"])
    gate=dict(exact=True,abstention=True,updates=True,reordered=True,empty_library=True,
              alternative_selected=z["chosen_ac3"]+z["chosen_frontier"]>0,
              work_vs_static=z["work"]<=.95*summary["static"]["work"],
              work_vs_best_fixed=z["work"]<=.95*summary[best]["work"],
              latency_vs_best_fixed=z["ns"]<=.95*min(summary[a]["ns"] for a in ARMS[:-1]),
              stratum_no_regression=all(v["learned"]["work"]<=1.1*min(v[a]["work"] for a in ARMS[:-1]) for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=dict(strata),rounds=tot,records=records,best_fixed=best,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=digest(Path(__file__).read_bytes())
    if phase=="train":
        s,a,rec=train();s["source_sha256"]=source;p.write_bytes(canonical(s)+b"\n");result=dict(audit=a,rules=s["rules"],records=rec)
    else:
        assert phase=="test";s=json.loads(p.read_bytes());assert s["source_sha256"]==source;result=test(s)
    result.update(protocol=PROTOCOL,phase=phase,source_sha256=source,skill_sha256=digest(p.read_bytes()),unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

