"""M16.1: exact recursive goal decomposition, with shared separator bindings."""
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from hashlib import sha256
from statistics import median
from random import Random
from time import perf_counter_ns
import json
from .multivariable_strategy_gate import prepare,partial_truth
from .generic_constraint_graph_gate import resolve,status
from .conjunctive_goals_gate import SharedExplorer,groups
from .variable_route_discovery_gate import TERMINAL
from .global_conjunctive_budget_gate import CUTOFF
from .compositional_procedures_gate import Meter,Exhausted

PROTOCOL="mcn-hierarchical-decomposition-v1"
SEEDS=tuple(range(161101,161107))
KINDS=("chain","bowtie","disconnected","cycle","dense","star","conflict","historical","duplicate","frustrated")
ARMS=("global","components","separator")
CAPS=(4,16,64,256,1024)
REPEATS=3

def fixture(seed,kind):
    rng=Random(seed*131+sum(map(ord,kind)));n=5 if seed%2 else 6
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)]
    ds=[[tok() for _ in range(rng.randint(2,4))] for _ in roots]
    if kind=="frustrated":ds=[[tok() for _ in range(3)] for _ in roots]
    rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            h=tok();add(root,"connected_to",h);add(h,TERMINAL,x)
            if kind=="duplicate":add(h,TERMINAL,x)
    pairs=[(i,i+1) for i in range(n-1)]
    if kind=="bowtie":pairs=[(0,1),(1,2),(2,0),(2,3),(3,4),(4,2)]+([(4,5)] if n==6 else [])
    elif kind=="disconnected":pairs=[(i,i+1) for i in range(n-1) if i!=2]
    elif kind in ("cycle","frustrated"):pairs.append((n-1,0))
    elif kind=="dense":pairs=[(i,j) for i in range(n) for j in range(i+1,n)]
    elif kind=="star":pairs=[(0,j) for j in range(1,n)]
    edges=[]
    for k,(i,j) in enumerate(pairs):
        p="belongs_to" if k==0 and kind in ("conflict","historical") else "connected_to"
        edges.append((i,j,p))
        for a,x in enumerate(ds[i]):
            if p=="belongs_to":
                y=ds[j][a%len(ds[j])]
                add(x,p,y,2)
                add(x,p,tok(),2 if kind=="conflict" else 1)
            else:
                for b,y in enumerate(ds[j]):
                    allowed=((a%2)^(b%2))==int(k==len(pairs)-1) if kind=="frustrated" else (a==b==0 or rng.random()<(0.8 if kind=="dense" else 0.35))
                    if allowed:
                        add(x,p,y)
                        if kind=="duplicate" and a==b==0:add(x,p,y)
    rng.shuffle(edges);rng.shuffle(rows)
    return rows,roots,edges

def plan(vertices,edge_ids,edges,mode,m):
    if mode=="global":return ("leaf",vertices,edge_ids)
    adj={v:set() for v in vertices}
    for k in edge_ids:
        m.charge("plan_edges");i,j,_=edges[k];adj[i].add(j);adj[j].add(i)
    def components(skip=None):
        todo=set(vertices)-{skip};result=[]
        while todo:
            v=min(todo);todo.remove(v);group={v};stack=[v]
            while stack:
                a=stack.pop();m.charge("plan_vertices")
                for b in adj[a]:
                    m.charge("plan_neighbors")
                    if b in todo:todo.remove(b);group.add(b);stack.append(b)
            result.append(tuple(sorted(group)))
        return result
    def sub(vs):
        s=set(vs);ks=[]
        for k in edge_ids:
            m.charge("plan_partition")
            if edges[k][0] in s and edges[k][1] in s:ks.append(k)
        return plan(vs,tuple(ks),edges,mode,m)
    cs=components()
    if len(cs)>1:
        m.charge("component_splits")
        return ("product",tuple(sub(c) for c in cs))
    if mode=="separator" and len(vertices)>=3:
        options=[]
        for v in vertices:
            m.charge("separator_checks");gs=components(v)
            if len(gs)>1:options.append((max(map(len,gs)),-len(gs),v,gs))
        if options:
            _,_,v,gs=min(options);m.charge("separator_splits")
            return ("separator",v,tuple(sub(tuple(sorted(c+(v,)))) for c in gs))
    return ("leaf",vertices,edge_ids)

def leaf(vertices,ks,ds,edges,ix,fixed,m):
    incident={v:[] for v in vertices}
    for k in ks:
        i,j,p=edges[k];incident[i].append(k);incident[j].append(k);m.charge("leaf_setup")
    order=sorted(vertices,key=lambda v:(1 if v in fixed else len(ds[v]),-len(incident[v]),v))
    m.charge("leaf_order")
    result=[];assign={}
    def visit(depth):
        m.charge("states")
        if depth==len(order):
            m.charge("local_emissions");result.append(tuple(sorted(assign.items())));return
        v=order[depth]
        for x in ((fixed[v],) if v in fixed else ds[v]):
            m.charge("candidate_checks");assign[v]=x
            for k in incident[v]:
                i,j,p=edges[k]
                if i not in assign or j not in assign:continue
                m.charge("constraint_probes")
                if not ix.get((p,assign[i]),{}).get(assign[j]):break
            else:visit(depth+1)
            del assign[v]
    visit(0);return result

def execute(node,ds,edges,ix,fixed,m):
    m.charge("procedure_calls")
    kind=node[0]
    if kind=="leaf":return leaf(node[1],node[2],ds,edges,ix,fixed,m)
    if kind=="separator":
        v,children=node[1:];values=(fixed[v],) if v in fixed else ds[v]
    else:v=None;children=node[1];values=(None,)
    result=[]
    for x in values:
        m.charge("composition_contexts")
        bound=fixed if v is None else dict(fixed,**{})|{v:x}
        partial=[()]
        for child in children:
            if not partial:break
            rel=execute(child,ds,edges,ix,bound,m);joined=[]
            for a in partial:
                for b in rel:
                    m.charge("join_candidates");merged=dict(a)
                    for k,value in b:
                        m.charge("join_binding_reads")
                        if k in merged and merged[k]!=value:break
                        merged[k]=value
                    else:
                        m.charge("join_emissions");joined.append(tuple(sorted(merged.items())))
            partial=joined
        result.extend(partial)
    return result

def solve(parts,edges,ix,mode,cap=None):
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped]
        for p in parts:
            for _ in p:m.charge("input_proofs")
        p=plan(tuple(range(len(ds))),tuple(range(len(edges))),edges,mode,m)
        plan_ns=perf_counter_ns()-t;plan_work=m.total
        bindings=execute(p,ds,edges,ix,{},m);out={}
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
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
            bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values()))
    except Exhausted:return {},False,dict(work=m.total)

def main():
    totals=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};audit=Counter();records=[]
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            if kind in ("frustrated","conflict"):assert not truth
            for rep in range(REPEATS):
                ex=[SharedExplorer(adj,r) for r in roots];last=0
                for cap in CAPS:
                    packets=[x.advance(cap-last) for x in ex];last=cap
                    parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
                    expected=partial_truth(truth,parts);res={}
                    if rep==0:assert resolve(parts,edges,ix)[0]==expected
                    order=list(ARMS);Random(seed*31+cap+rep).shuffle(order)
                    for a in order:
                        out,ok,m=solve(parts,edges,ix,a);assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[a]=m;totals[rep][a].update(m)
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for a in ARMS:strata[kind][a].update(res[a])
                        records.append(dict(seed=seed,kind=kind,cap=cap,complete=complete,arms=res))
                assert complete and parts==refs
                if rep==0:
                    audit["cases"]+=1;audit["positive"]+=bool(truth);audit["ambiguous"]+=len(truth)>1
                    audit["final_bindings"]+=len(truth);audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                    for cap in (16,64,256):
                        out,ok,m=solve(refs,edges,ix,"separator",cap)
                        assert m["work"]<=cap and (out==truth if ok else not out)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                    perm=list(reversed(range(len(edges))))
                    out,ok,_=solve(refs,[edges[k] for k in perm],ix,"separator")
                    restored={key:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(k)] for k in range(len(edges))) for key,fs in out.items()}
                    assert ok and restored==truth;audit["reordered"]+=1
                    if truth:
                        key=min(truth);eid=min(truth[key][0])[-1];old=next(r for r in rows if r["id"]==eid)
                        changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                        ni,_,nr,nt=prepare(changed,roots,edges);assert nt!=truth
                        out,ok,_=solve(nr,edges,ni,"separator");assert ok and out==nt;audit["updates"]+=1
    summary={a:{k:median([r[a][k] for r in totals]) for k in sorted(set().union(*(set(r[a]) for r in totals)))} for a in ARMS}
    z=summary["separator"];b=summary["global"];c=summary["components"]
    gate=dict(exact=True,abstention=True,updates=True,reordered=True,
        components_exercised=c.get("component_splits",0)>0,separator_exercised=z.get("separator_splits",0)>0,
        work_vs_global=z["work"]<=.95*b["work"],work_vs_components=z["work"]<=.95*c["work"],
        latency_vs_global=z["ns"]<=.95*b["ns"],
        stratum_no_regression=all(v["separator"]["work"]<=1.1*v["global"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        audit=dict(audit),summary=summary,strata=strata,rounds=totals,records=records,repeats=REPEATS,
        gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

