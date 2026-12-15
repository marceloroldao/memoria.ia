"""M16.7: cumulative acquisition of verified connected procedure compositions."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
from time import perf_counter_ns
from random import Random
import json,sys
from . import acquired_hierarchical_schema_gate as a
from . import connected_schema_composition_gate as prev
from . import hierarchical_decomposition_gate as h
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .variable_route_discovery_gate import TERMINAL
from .compositional_procedures_gate import Meter,Exhausted

PROTOCOL="mcn-cumulative-composite-schemas-v1"
TRAIN=tuple(range(167101,167109))
TEST=tuple(range(167201,167207))
TRAIN_KINDS=("chain_star","triangle_star","two_triangles","typed_triangle")
KINDS=TRAIN_KINDS+("nested_second","nested_pair","unknown","cross","conflict","historical")
ARMS=("global","compiler","first","second")
CAPS=h.CAPS
REPEATS=3
P="connected_to"
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()

def first_library():
    raw=Path(__file__).with_name("m16_5_frozen_hierarchical_schemas.json").read_bytes()
    return tuple(dict(s,generation=1) for s in a.load(json.loads(raw))),digest(raw)

def topology(kind):
    if kind in TRAIN_KINDS:return prev.topology(kind)
    if kind in ("conflict","historical"):return prev.topology("typed_triangle")
    if kind=="unknown":return prev.topology("unknown_block")
    if kind=="cross":return prev.topology("cross_constraint")
    if kind=="nested_second":
        n,es=prev.topology("two_triangles");w,local=a.topology("triangle3")
    else:
        assert kind=="nested_pair"
        n,es=prev.topology("two_triangles");w,local=prev.topology("two_triangles")
    mapping=[n-1]+list(range(n,n+w-1))
    return n+w-1,es+[(mapping[i],mapping[j],p) for i,j,p in local]

def fixture(seed,kind):
    rng=Random(seed*197+sum(map(ord,kind)));n,edges=topology(kind)
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)];ds=[[tok() for _ in range(2+int(rng.random()<.25))] for _ in roots]
    rows=[]
    def add(s,p,o,epoch=1):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,P,mid);add(mid,TERMINAL,x)
    for k,(i,j,p) in enumerate(edges):
        for u,x in enumerate(ds[i]):
            if p!=P:
                y=ds[j][u%len(ds[j])]
                add(x,p,y,2 if kind in ("conflict","historical") else 1)
                if k==0 and kind in ("conflict","historical"):add(x,p,tok(),2 if kind=="conflict" else 1)
            else:
                for v,y in enumerate(ds[j]):
                    if u==v==0 or rng.random()<.35:add(x,p,y)
    perm=list(range(n));rng.shuffle(perm);mapping={old:new for new,old in enumerate(perm)}
    roots=[roots[v] for v in perm];edges=[(mapping[i],mapping[j],p) for i,j,p in edges]
    rng.shuffle(edges);rng.shuffle(rows);return rows,roots,edges

def connected(vs,ks,edges,lib,m,depth=0):
    # Match exact full subgoal before recursive decomposition; no evidence in plan.
    for s in lib:
        m.charge("schema_reads")
        if s["n"]!=len(vs):continue
        node=a.schema_map(s,vs,ks,edges,m)
        if node is not None:
            m.charge("schema_hits");m.charge("gen"+str(s["generation"])+"_hits")
            if depth and s["generation"]==2:m.charge("nested_gen2_hits")
            return node,1,s["generation"]==2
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
        return connected(verts,tuple(slots),edges,lib,m,depth+1)
    cs=components()
    if len(cs)>1:
        m.charge("component_splits");children=[sub(v) for v in cs]
        return ("product",tuple(p for p,_,_ in children)),sum(n for _,n,_ in children),any(g for _,_,g in children)
    if len(vs)>=3:
        options=[]
        for v in vs:
            m.charge("separator_checks");gs=components(v)
            if len(gs)>1:
                hits=0;second=0
                for g in gs:
                    for s in lib:
                        m.charge("size_hint_reads")
                        if s["n"]==len(g)+1:
                            hits+=1;second+=s["generation"]==2;break
                options.append((-hits,-second,max(map(len,gs)),-len(gs),v,gs))
        if options:
            _,_,_,_,v,gs=min(options);m.charge("separator_splits")
            children=[sub(tuple(sorted(g+(v,)))) for g in gs]
            if sum(n>0 for _,n,_ in children)>=2:
                m.charge("connected_compositions")
                if any(g for _,_,g in children):m.charge("gen2_compositions")
            return ("separator",v,tuple(p for p,_,_ in children)),sum(n for _,n,_ in children),any(g for _,_,g in children)
    m.charge("schema_fallbacks");return ("leaf",vs,ks),0,False

def solve(parts,edges,ix,arm,lib,cap=None):
    # Both library arms use the identical engine and mandatory contract validation.
    if arm in ("global","compiler"):return prev.solve(parts,edges,ix,arm,(),cap)
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        node,_,_=connected(tuple(range(n)),tuple(range(len(edges))),edges,lib,m)
        def charge(q):
            m.charge("contract_nodes")
            if q[0]=="leaf":
                for _ in q[1]+q[2]:m.charge("contract_slots")
            else:
                for ch in (q[2] if q[0]=="separator" else q[1]):charge(ch)
        charge(node);a.validate(node,n,edges)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        bindings=h.execute(node,ds,edges,ix,{},m);out={}
        for row in bindings:
            key=tuple(v for _,v in row);assert len(key)==n and key not in out;fs=[]
            for i,v in enumerate(key):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in edges:
                m.charge("witness_reads");ws=ix.get((p,key[i]),{}).get(key[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[key]=tuple(fs)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
            bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node
    except Exhausted:return {},False,dict(work=m.total),None

def train(first):
    candidates=[];audit=Counter();records=[]
    for seed in TRAIN:
        for kind in TRAIN_KINDS:
            rows,roots,edges=fixture(seed,kind);ix,_,parts,truth=prepare(rows,roots,edges)
            out,ok,m,node=solve(parts,edges,ix,"first",first);assert ok and out==truth and truth
            audit["episodes"]+=1
            if not m.get("connected_compositions",0):
                audit["no_composite"]+=1;continue
            a.validate(node,len(roots),edges)
            meter=Meter();found=None
            # Reject redundant isomorphic whole-goal schemas, aggregate distinct
            # verified experiences rather than store copies.
            for s in list(first)+candidates:
                if s["n"]!=len(roots):continue
                mapped=a.schema_map(s,tuple(range(len(roots))),tuple(range(len(edges))),edges,meter)
                if mapped is not None:found=s;break
            audit["admission_work"]+=meter.total
            if found is not None:
                audit["redundant_rejected"]+=1
                if found["generation"]==2:found["support"]+=1
            else:
                candidates.append(dict(n=len(roots),edges=edges,plan=node,generation=2,support=1))
            audit["verified_compositions"]+=1
            records.append(dict(seed=seed,kind=kind,bindings=len(out),first_hits=m.get("gen1_hits",0),
                compositions=m["connected_compositions"],admission_work=meter.total,redundant=found is not None))
    schemas=[s for s in candidates if s["support"]>=2]
    audit["insufficient_support"]+=len(candidates)-len(schemas)
    audit["admitted"]+=len(schemas)
    return schemas,dict(audit),records

def load_second(skill,first,first_sha):
    assert skill["v"]==1 and skill["first_sha256"]==first_sha and not set(skill["training"])&set(TEST)
    out=[]
    for s in skill["schemas"]:
        assert s["generation"]==2 and s["support"]>=2 and 5<=s["n"]<=9
        edges=tuple(tuple(e) for e in s["edges"]);node=a.freeze_node(s["plan"]);a.validate(node,s["n"],edges)
        item=dict(n=s["n"],edges=edges,plan=node,generation=2)
        # No duplicate schema shape, even under role permutation.
        for prior in list(first)+out:
            if prior["n"]==s["n"]:
                assert a.schema_map(prior,tuple(range(s["n"])),tuple(range(len(edges))),edges,Meter()) is None
        out.append(item)
    return tuple(out)+first

def test(first,second):
    tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS};audit=Counter();records=[]
    for seed in TEST:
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
                        lib=second if arm=="second" else first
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
                    audit["gen2_cases"]+=res["second"].get("gen2_hits",0)>0
                    audit["nested_gen2_cases"]+=res["second"].get("nested_gen2_hits",0)>0
                    audit["gen2_composition_cases"]+=res["second"].get("gen2_compositions",0)>0
                    audit["fallback_cases"]+=res["second"].get("schema_fallbacks",0)>0
                    out,ok,_,_=solve(refs,edges,ix,"second",());assert ok and out==truth;audit["empty_library"]+=1
                    for budget in (16,64,256):
                        out,ok,m,_=solve(refs,edges,ix,"second",second,budget)
                        assert m["work"]<=budget and (out==truth if ok else not out)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                    perm=list(reversed(range(len(edges))))
                    out,ok,_,_=solve(refs,[edges[k] for k in perm],ix,"second",second)
                    restored={key:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(k)] for k in range(len(edges))) for key,fs in out.items()}
                    assert ok and restored==truth;audit["reordered"]+=1
                    eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
                    changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                    ni,_,nr,nt=prepare(changed,roots,edges)
                    out,ok,_,_=solve(nr,edges,ni,"second",second);assert ok and out==nt
                    audit["updates"]+=1;audit["changed_result"]+=nt!=truth
    for s in second:
        if s["generation"]!=2:continue
        try:a.validate(("leaf",tuple(range(s["n"])),tuple(range(len(s["edges"])-1))),s["n"],s["edges"])
        except AssertionError:audit["invalid_schema_rejected"]+=1
        else:raise AssertionError("invalid schema admitted")
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z=summary["second"];f=summary["first"];b=summary["compiler"];g=summary["global"]
    gate=dict(exact=True,abstention=True,updates=True,reordered=True,empty_library=True,
        invalid_schema=audit["invalid_schema_rejected"]>0,gen2_reuse=audit["gen2_cases"]>0,
        nested_reuse=audit["nested_gen2_cases"]>0,gen2_composition=audit["gen2_composition_cases"]>0,
        fallback=audit["fallback_cases"]>0,work_vs_first=z["work"]<=.95*f["work"],
        latency_vs_first=z["ns"]<=.95*f["ns"],work_vs_compiler=z["work"]<=.95*b["work"],
        work_vs_global=z["work"]<=.95*g["work"],
        stratum_no_regression=all(v["second"]["work"]<=1.1*v["first"]["work"] for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=strata,rounds=tot,records=records,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=digest(Path(__file__).read_bytes());first,first_sha=first_library()
    if phase=="train":
        schemas,audit,records=train(first)
        skill=dict(v=1,source_sha256=source,first_sha256=first_sha,training=list(TRAIN),schemas=schemas)
        p.write_bytes(canonical(skill)+b"\n");result=dict(audit=audit,records=records,schema_support=[s["support"] for s in schemas])
    else:
        assert phase=="test";skill=json.loads(p.read_bytes());assert skill["source_sha256"]==source
        result=test(first,load_second(skill,first,first_sha))
    result.update(protocol=PROTOCOL,phase=phase,source_sha256=source,first_sha256=first_sha,skill_sha256=digest(p.read_bytes()),unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

