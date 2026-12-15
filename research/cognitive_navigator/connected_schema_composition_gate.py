"""M16.6: compose frozen acquired schemas across shared separator roles."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
from time import perf_counter_ns
from random import Random
import json
from . import acquired_hierarchical_schema_gate as a
from . import hierarchical_decomposition_gate as h
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .variable_route_discovery_gate import TERMINAL
from .compositional_procedures_gate import Meter,Exhausted

PROTOCOL="mcn-connected-schema-composition-v1"
SEEDS=tuple(range(166201,166207))
KINDS=("chain_star","triangle_star","two_triangles","typed_triangle","nested","unknown_block","cross_constraint","conflict","historical","duplicate")
ARMS=("global","compiler","acquired")
CAPS=h.CAPS
REPEATS=3
P="connected_to"

def topology(kind):
    # Independent blocks share a single vertex; no complete training graph repeated.
    blocks={"chain_star":("chain3","star4"),"triangle_star":("triangle3","star4"),
            "two_triangles":("triangle3","triangle3"),"typed_triangle":("typed4","triangle3"),
            "nested":("triangle3","chain3","triangle3"),
            "unknown_block":("cycle4","triangle3"),"cross_constraint":("triangle3","star4"),
            "conflict":("typed4","triangle3"),"historical":("typed4","triangle3"),
            "duplicate":("triangle3","star4")}
    edges=[];n=0;anchor=None
    for idx,name in enumerate(blocks[kind]):
        width,local=a.topology(name)
        if idx==0:
            mapping=list(range(width));n=width
        else:
            mapping=[anchor]+list(range(n,n+width-1));n+=width-1
        edges.extend((mapping[i],mapping[j],p) for i,j,p in local)
        # For stars, shared root is central; for chains choose terminal.
        anchor=mapping[-1]
    if kind=="cross_constraint":edges.append((0,n-1,"located_at"))
    return n,edges

def fixture(seed,kind):
    rng=Random(seed*193+sum(map(ord,kind)));n,edges=topology(kind)
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)]
    ds=[[tok() for _ in range(2+int(rng.random()<.4))] for _ in roots]
    rows=[]
    def add(s,p,o,epoch=1):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,P,mid);add(mid,TERMINAL,x)
            if kind=="duplicate":add(mid,TERMINAL,x)
    for k,(i,j,p) in enumerate(edges):
        for u,x in enumerate(ds[i]):
            if p!=P:
                y=ds[j][u%len(ds[j])]
                add(x,p,y,2 if kind in ("conflict","historical") else 1)
                if k==0 and kind in ("conflict","historical"):add(x,p,tok(),2 if kind=="conflict" else 1)
            else:
                for v,y in enumerate(ds[j]):
                    if u==v==0 or rng.random()<.38:
                        add(x,p,y)
                        if kind=="duplicate" and u==v==0:add(x,p,y)
    perm=list(range(n));rng.shuffle(perm);mapping={old:new for new,old in enumerate(perm)}
    roots=[roots[v] for v in perm];edges=[(mapping[i],mapping[j],p) for i,j,p in edges]
    rng.shuffle(edges);rng.shuffle(rows);return rows,roots,edges

def connected_plan(vs,ks,edges,lib,m):
    for schema in lib:
        m.charge("schema_reads")
        if schema["n"]!=len(vs):continue
        node=a.schema_map(schema,vs,ks,edges,m)
        if node is not None:m.charge("schema_hits");return node,1
    adj={v:set() for v in vs}
    for k in ks:
        m.charge("plan_edges");i,j,_=edges[k];adj[i].add(j);adj[j].add(i)
    def components(skip=None):
        todo=set(vs)-{skip};result=[]
        while todo:
            v=min(todo);todo.remove(v);group={v};stack=[v]
            while stack:
                u=stack.pop();m.charge("plan_vertices")
                for w in sorted(adj[u]):
                    m.charge("plan_neighbors")
                    if w in todo:todo.remove(w);group.add(w);stack.append(w)
            result.append(tuple(sorted(group)))
        return result
    def sub(verts):
        s=set(verts);slots=[]
        for k in ks:
            m.charge("plan_partition")
            if edges[k][0] in s and edges[k][1] in s:slots.append(k)
        return connected_plan(verts,tuple(slots),edges,lib,m)
    cs=components()
    if len(cs)>1:
        m.charge("component_splits");children=[sub(v) for v in cs]
        return ("product",tuple(p for p,_ in children)),sum(n for _,n in children)
    # Prefer separators exposing previously acquired block sizes, then balance.
    # No solution data consulted. Count every candidate and shape-size check.
    if len(vs)>=3:
        options=[]
        for v in vs:
            m.charge("separator_checks");gs=components(v)
            if len(gs)>1:
                hits=0
                for g in gs:
                    for s in lib:
                        m.charge("size_hint_reads")
                        if s["n"]==len(g)+1:hits+=1;break
                options.append((-hits,max(map(len,gs)),-len(gs),v,gs))
        if options:
            _,_,_,v,gs=min(options);m.charge("separator_splits")
            children=[sub(tuple(sorted(g+(v,)))) for g in gs]
            learned=sum(n for _,n in children)
            if sum(n>0 for _,n in children)>=2:m.charge("connected_compositions")
            return ("separator",v,tuple(p for p,_ in children)),learned
    m.charge("schema_fallbacks");return ("leaf",vs,ks),0

def solve(parts,edges,ix,mode,lib,cap=None):
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        if mode=="acquired":
            node,_=connected_plan(tuple(range(n)),tuple(range(len(edges))),edges,lib,m)
            # Audit interface on every execution, including all fallback obligations.
            # Charge visits proportional to all explicit plan vertices/edge slots.
            def charge_contract(q):
                m.charge("contract_nodes")
                if q[0]=="leaf":
                    for _ in q[1]+q[2]:m.charge("contract_slots")
                else:
                    for ch in (q[2] if q[0]=="separator" else q[1]):charge_contract(ch)
            charge_contract(node);a.validate(node,n,edges)
        else:node=h.plan(tuple(range(n)),tuple(range(len(edges))),edges,"global" if mode=="global" else "separator",m)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        bindings=h.execute(node,ds,edges,ix,{},m);out={}
        for row in bindings:
            key=tuple(v for _,v in row)
            assert len(key)==n and key not in out
            fs=[]
            for i,v in enumerate(key):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in edges:
                m.charge("witness_reads");ws=ix.get((p,key[i]),{}).get(key[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[key]=tuple(fs)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
            bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node
    except Exhausted:return {},False,dict(work=m.total),None

def main():
    raw=Path(__file__).with_name("m16_5_frozen_hierarchical_schemas.json").read_bytes()
    skill=json.loads(raw);lib=a.load(skill)
    assert not set(skill["training"])&set(SEEDS)
    tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS};audit=Counter();records=[]
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            if kind=="conflict":assert not truth
            for rep in range(REPEATS):
                ex=[SharedExplorer(adj,r) for r in roots];last=0
                for cap in CAPS:
                    packets=[x.advance(cap-last) for x in ex];last=cap
                    parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
                    expected=partial_truth(truth,parts);res={}
                    if rep==0:assert resolve(parts,edges,ix)[0]==expected
                    order=list(ARMS);Random(seed*31+cap+rep).shuffle(order)
                    for arm in order:
                        out,ok,m,node=solve(parts,edges,ix,arm,lib);assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[arm]=m;tot[rep][arm].update(m)
                        if rep==0:a.validate(node,len(roots),edges)
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for arm in ARMS:strata[kind][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,cap=cap,arms=res))
                assert complete and parts==refs
                if rep==0:
                    audit["cases"]+=1;audit["positive"]+=bool(truth);audit["final_bindings"]+=len(truth)
                    audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                    audit["connected_cases"]+=res["acquired"].get("connected_compositions",0)>0
                    audit["fallback_cases"]+=res["acquired"].get("schema_fallbacks",0)>0
                    out,ok,_,_=solve(refs,edges,ix,"acquired",());assert ok and out==truth
                    audit["empty_library"]+=1
                    for budget in (16,64,256):
                        out,ok,m,_=solve(refs,edges,ix,"acquired",lib,budget)
                        assert m["work"]<=budget and (out==truth if ok else not out)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                    perm=list(reversed(range(len(edges))))
                    out,ok,_,_=solve(refs,[edges[k] for k in perm],ix,"acquired",lib)
                    restored={key:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(k)] for k in range(len(edges))) for key,fs in out.items()}
                    assert ok and restored==truth;audit["reordered"]+=1
                    eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
                    changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                    ni,_,nr,nt=prepare(changed,roots,edges)
                    out,ok,_,_=solve(nr,edges,ni,"acquired",lib);assert ok and out==nt
                    audit["updates"]+=1;audit["changed_result"]+=nt!=truth
                    # Deliberately drop a cross-block obligation: interface checker must reject.
                    bad=("leaf",tuple(range(len(roots))),tuple(range(len(edges)-1)))
                    try:a.validate(bad,len(roots),edges)
                    except AssertionError:audit["missing_obligation_rejected"]+=1
                    else:raise AssertionError("invalid plan admitted")
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z=summary["acquired"];b=summary["compiler"];g=summary["global"]
    gate=dict(exact=True,abstention=True,updates=True,reordered=True,contract_reject=True,
              connected_composition=audit["connected_cases"]>0,fallback=audit["fallback_cases"]>0,
              empty_library=True,work_vs_compiler=z["work"]<=.95*b["work"],
              work_vs_global=z["work"]<=.95*g["work"],latency_vs_compiler=z["ns"]<=.95*b["ns"],
              stratum_no_regression=all(v["acquired"]["work"]<=1.1*v["compiler"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        library_sha256=sha256(raw).hexdigest(),audit=dict(audit),summary=summary,strata=strata,rounds=tot,
        records=records,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS,unsafe=0,provider_calls=0),sort_keys=True))
if __name__=="__main__":main()

