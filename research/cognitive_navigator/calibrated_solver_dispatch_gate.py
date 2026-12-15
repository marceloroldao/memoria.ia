"""M16.15: calibrated exact solver dispatch under heterogeneous domain regimes."""
from collections import Counter,defaultdict
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json,sys
from . import refined_role_signature_gate as ref
from . import bounded_separator_recognition_gate as prev
from . import exact_composition_transfer_gate as base
from . import multivariable_strategy_gate as oracle
from .compositional_procedures_gate import Meter,Exhausted
from . import acquired_hierarchical_schema_gate as a

TRAIN=(1615101,1615102,1615103)
TEST=tuple(range(1615201,1615205))
REGIMES=("narrow","wide_sparse","dense","disjoint_dense","late_veto","connected_veto","typed_veto","cross_veto")
ARMS=("global","refined","learned")
REPEATS=3
PROTOCOL="mcn-m16.15-exact-dispatch-v1"

def fixture(seed,regime,schemas):
    kind={"narrow":"g7_typed","wide_sparse":"g7_g7","dense":"g9_star","disjoint_dense":"disjoint","late_veto":"disjoint","connected_veto":"g7_typed","typed_veto":"typed_veto","cross_veto":"cross_veto"}[regime]
    n,edges=base.topology(kind,schemas)
    rng=Random(seed*197+sum(map(ord,regime)))
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)]
    widths=[2]*n
    density=.35
    if regime=="wide_sparse":widths=[4]*n;density=.12
    if regime=="dense":widths=[3]*n;density=.65
    if regime=="disjoint_dense":widths=[3 if v<7 else 2 for v in range(n)];density=.8
    if regime in ("late_veto","connected_veto"):
        widths=[4 if v<7 else 5 for v in range(n)];density=1
    ds=[[tok() for _ in range(w)] for w in widths];rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,base.prev.P,mid);add(mid,base.prev.TERMINAL,x)
    veto=next((k for k,(i,j,p) in enumerate(edges) if i>=7 and j>=7),None) if regime in ("late_veto","connected_veto") else None
    if regime in ("late_veto","connected_veto"):assert veto is not None
    for k,(i,j,p) in enumerate(edges):
        if k==veto:continue
        for u,x in enumerate(ds[i]):
            if p!=base.prev.P:add(x,p,ds[j][u%len(ds[j])])
            else:
                for v,y in enumerate(ds[j]):
                    if u==v==0 or rng.random()<density:add(x,p,y)
    perm=list(range(n));rng.shuffle(perm);mp={v:i for i,v in enumerate(perm)}
    roots=[roots[v] for v in perm];edges=[(mp[i],mp[j],p) for i,j,p in edges];rng.shuffle(edges);rng.shuffle(rows)
    return rows,roots,edges

def prepare(rows,roots,edges):
    # Independent reference projection and route proof enumeration, then fixed-role
    # depth-first Cartesian enumeration with only already-instantiated constraints.
    active=oracle.projection(oracle.core(rows));admitted=oracle.reference_active(rows,oracle.CUTOFF)
    assert {e.evidence_id for e in active}=={r["id"] for r in admitted}
    ix=oracle.build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    adj=defaultdict(list)
    for e in active:adj[e.subject].append(e)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    parts=[oracle.reference(rows,s,oracle.CUTOFF,oracle.TRANSIT,oracle.TERMINAL,oracle.LIMIT) for s in roots]
    ds=[oracle.groups(p) for p in parts];relations=defaultdict(set)
    for r in admitted:relations[r["subject"],r["predicate"],r["object"]].add(r["id"])
    checks=[[] for _ in roots]
    for i,j,p in edges:checks[max(i,j)].append((i,j,p))
    truth={};key=[]
    def visit(v):
        if v==len(ds):
            k=tuple(key)
            truth[k]=tuple(set(ds[i][x]) for i,x in enumerate(k))+tuple(set(relations[k[i],p,k[j]]) for i,j,p in edges)
            return
        for x in sorted(ds[v]):
            key.append(x)
            if all(relations.get((key[i],p,key[j])) for i,j,p in checks[v]):visit(v+1)
            key.pop()
    visit(0)
    return ix,adj,parts,truth

def context(parts,edges,ix,m):
    # Cheap feature, no answer, no graph-family/seed labels.
    ds=[]
    for ps in parts:
        d=set()
        for value,path in ps:m.charge("feature_proof_reads");d.add(value)
        m.charge("feature_domain_reads");ds.append(d)
    widths=[len(d) for d in ds];num=den=0
    for i,j,p in edges:
        m.charge("feature_edge_reads");den+=widths[i]*widths[j]
        for x in ds[i]:
            m.charge("feature_index_reads")
            num+=min(widths[j],len(ix.get((p,x),{})))
    shape="wide" if max(widths)>=4 else "narrow"
    spread="unequal" if max(widths)>min(widths) else "equal"
    density="low" if 3*num<=den else "high" if 3*num>=2*den else "mid"
    m.charge("strategy_reads")
    return (shape,spread,density)

def fixed(parts,edges,ix,arm,lib,cap=None):
    return prev.solve(parts,edges,ix,"global" if arm=="global" else "bounded",lib,cap)

def solve(parts,edges,ix,arm,lib,rules,complete,cap=None):
    if arm!="learned":return fixed(parts,edges,ix,arm,lib,cap)
    t=perf_counter_ns();m=Meter(cap)
    try:
        m.charge("dispatch")
        if complete:
            key=context(parts,edges,ix,m);choice=rules.get(key,"global")
        else:choice="global"
        m.charge("selected_"+choice)
    except Exhausted:return {},False,dict(work=m.total),None,()
    dt=perf_counter_ns()-t
    out,ok,z,node,ps=fixed(parts,edges,ix,choice,lib,None if cap is None else cap-m.total)
    if not ok:return {},False,dict(work=z["work"]+m.total),None,()
    z.update(dict(m.m));z["work"]+=m.total;z["plan_work"]+=m.total;z["ns"]+=dt;z["plan_ns"]+=dt
    return out,ok,z,node,ps

def train(schemas,lib):
    costs=defaultdict(Counter);records=[]
    for seed in TRAIN:
        for regime in REGIMES:
            rows,roots,edges=fixture(seed,regime,schemas);ix,_,parts,truth=prepare(rows,roots,edges)
            m=Meter();m.charge("dispatch");key=context(parts,edges,ix,m);m.charge("selected_global")
            c=costs[key];c["episodes"]+=1;c["feature_work"]+=m.total;measured={}
            for arm in ARMS[:2]:
                out,ok,z,_,_=fixed(parts,edges,ix,arm,lib);assert ok and out==truth
                c[arm]+=z["work"];measured[arm]=z["work"]
            records.append(dict(seed=seed,regime=regime,key=key,cost=measured,feature_work=m.total))
    rules=[]
    for k,c in sorted(costs.items()):
        # Demand at least 5% metered saving including the selector cost.
        choice="refined" if c["refined"]+c["feature_work"]<=.95*c["global"] else "global"
        rules.append(dict(key=k,cost=dict(c),choice=choice))
    return rules,records

def test(schemas,lib,rules):
    audit=Counter();records=[];tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in REGIMES}
    for seed in TEST:
        for regime in REGIMES:
            rows,roots,e=fixture(seed,regime,schemas);ix,adj,refs,truth=prepare(rows,roots,e)
            assert (not truth) if regime in ("late_veto","connected_veto") else bool(truth)
            packets=[oracle.SharedExplorer(adj,r).advance(2) for r in roots]
            for phase,parts,complete in (("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)):
                expected=oracle.partial_truth(truth,parts)
                assert oracle.resolve(parts,e,ix)[0]==expected
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+len(phase)).shuffle(order);res={};plans={}
                    for arm in order:
                        out,ok,m,node,ps=solve(parts,e,ix,arm,lib,rules,complete)
                        assert ok and out==expected
                        a.validate(node,len(roots),e);assert complete or oracle.status(out,complete)!="unique"
                        res[arm]=m;plans[arm]=(node,ps);tot[rep][arm].update(m)
                    choice="refined" if res["learned"].get("selected_refined") else "global"
                    assert plans["learned"]==plans[choice]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["proof_parity"]+=len(ARMS);audit["incomplete"]+=not complete
                        audit["selected_"+choice]+=1
                        for arm in ARMS:strata[regime][arm].update(res[arm])
                        records.append(dict(seed=seed,regime=regime,phase=phase,choice=choice,arms=res))
                        if phase=="full":
                            audit["available_compositions"]+=res["refined"].get("gen3_compositions",0)>0
                            audit["selected_compositions"]+=res["learned"].get("gen3_compositions",0)>0
                            audit["positive_available_compositions"]+=bool(truth) and res["refined"].get("gen3_compositions",0)>0
                            audit["positive_selected_compositions"]+=bool(truth) and res["learned"].get("gen3_compositions",0)>0
                            if regime in ("typed_veto","cross_veto"):assert not res["learned"].get("nested_gen3_hits")
            for cap in (16,64,256,1024,4096):
                out,ok,m,_,_=solve(refs,e,ix,"learned",lib,rules,True,cap);assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=oracle.CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,e)
            out,ok,_,_,_=solve(nr,e,ni,"learned",lib,rules,True);assert ok and out==nt
            audit["updates"]+=1;audit["changed"]+=nt!=truth
            perm=list(reversed(range(len(e))));out,ok,_,_,_=solve(refs,[e[k] for k in perm],ix,"learned",lib,rules,True)
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(e))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
            audit["cases"]+=1;audit["positive"]+=bool(truth);audit["bindings"]+=len(truth);audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z,g,f=(summary[k] for k in ("learned","global","refined"))
    gate=dict(exact=True,plan_parity=True,budgets=True,updates=True,reorder=True,negative_controls=True,
        both_arms=audit["selected_global"]>0 and audit["selected_refined"]>0,
        positive_composition=audit["positive_selected_compositions"]>0,
        work_vs_global=z["work"]<=.95*g["work"],work_vs_refined=z["work"]<=.95*f["work"],
        latency_vs_global=z["ns"]<=.95*g["ns"],latency_vs_refined=z["ns"]<=.95*f["ns"],
        strata=all(v["learned"]["work"]<=1.1*min(v["global"]["work"],v["refined"]["work"]) for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=strata,records=records,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);schemas,sha=base.freeze.library();assert sha==base.FROZEN
    lib=ref.Refined(schemas,True);source=base.freeze.digest(Path(__file__).read_bytes())
    if phase=="train":
        rules,records=train(schemas,lib)
        frozen=dict(protocol=PROTOCOL,v=1,source_sha256=source,library_sha256=sha,training=list(TRAIN),rules=rules)
        p.write_bytes(base.freeze.canonical(frozen)+b"\n");r=dict(rules=rules,records=records,episodes=len(records))
    else:
        assert phase=="test";f=json.loads(p.read_bytes())
        assert f["source_sha256"]==source and f["library_sha256"]==sha and f["training"]==list(TRAIN) and not set(TRAIN)&set(TEST)
        rules={tuple(x["key"]):x["choice"] for x in f["rules"]}
        assert all(x["choice"]==("refined" if x["cost"]["refined"]+x["cost"]["feature_work"]<=.95*x["cost"]["global"] else "global") for x in f["rules"])
        r=test(schemas,lib,rules);r["test_seeds"]=TEST
    r.update(protocol=PROTOCOL,phase=phase,source_sha256=source,library_sha256=sha,policy_sha256=base.freeze.digest(p.read_bytes()),provider_calls=0)
    print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
