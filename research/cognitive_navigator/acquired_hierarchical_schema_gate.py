"""M16.5: acquire reusable role schemas from independently verified decomposition traces."""
from collections import Counter,defaultdict
from itertools import permutations,product
from pathlib import Path
from hashlib import sha256
from statistics import median
from random import Random
from time import perf_counter_ns
import json,sys
from . import hierarchical_decomposition_gate as h
from .multivariable_strategy_gate import prepare,partial_truth
from .generic_constraint_graph_gate import resolve,status
from .conjunctive_goals_gate import SharedExplorer,groups
from .compositional_procedures_gate import Meter,Exhausted
from .variable_route_discovery_gate import TERMINAL
from .global_conjunctive_budget_gate import CUTOFF

PROTOCOL="mcn-acquired-hierarchical-schemas-v1"
TRAIN=tuple(range(165101,165107))
TEST=tuple(range(165201,165207))
SHAPES=("chain3","star4","triangle3","typed4")
KINDS=SHAPES+("composite","cycle4","changed_type","parallel","conflict","historical")
ARMS=("global","compiler","acquired")
REPEATS=3
CAPS=h.CAPS
P="connected_to"
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()

def topology(kind):
    shapes={"chain3":(3,[(0,1,P),(1,2,P)]),"star4":(4,[(0,i,P) for i in (1,2,3)]),
            "triangle3":(3,[(0,1,P),(1,2,P),(2,0,P)]),
            "typed4":(4,[(0,1,"belongs_to"),(1,2,P),(2,3,"located_at")]),
            "cycle4":(4,[(i,(i+1)%4,P) for i in range(4)]),
            "changed_type":(3,[(0,1,P),(1,2,"located_at")]),
            "parallel":(3,[(0,1,P),(0,1,"located_at"),(1,2,P)])}
    if kind in ("conflict","historical"):kind="typed4"
    if kind=="composite":
        return 7,shapes["chain3"][1]+[(i+3,j+3,p) for i,j,p in shapes["star4"][1]]
    return shapes[kind]

def fixture(seed,kind,permute):
    rng=Random(seed*127+sum(map(ord,kind)));n,edges=topology(kind)
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)];ds=[[tok() for _ in range(2+int(rng.random()<.5))] for _ in roots]
    rows=[]
    def add(s,p,o,epoch=1):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,P,mid);add(mid,TERMINAL,x)
    for k,(i,j,p) in enumerate(edges):
        for a,x in enumerate(ds[i]):
            if p!=P:
                y=ds[j][a%len(ds[j])]
                add(x,p,y,2 if kind in ("conflict","historical") else 1)
                if k==0 and kind in ("conflict","historical"):add(x,p,tok(),2 if kind=="conflict" else 1)
            else:
                for b,y in enumerate(ds[j]):
                    if a==b==0 or rng.random()<.38:add(x,p,y)
    if permute:
        order=list(range(n));rng.shuffle(order);mapping={old:new for new,old in enumerate(order)}
        roots=[roots[v] for v in order];edges=[(mapping[i],mapping[j],p) for i,j,p in edges];rng.shuffle(edges)
    rng.shuffle(rows);return rows,roots,edges

def freeze_node(node):
    if node[0]=="leaf":return ("leaf",tuple(node[1]),tuple(node[2]))
    if node[0]=="separator":return ("separator",node[1],tuple(freeze_node(x) for x in node[2]))
    if node[0]=="product":return ("product",tuple(freeze_node(x) for x in node[1]))
    raise ValueError("unknown operation")

def validate(node,n,edges):
    # Independently certify partition interfaces: exact coverage, no omitted edges,
    # and disjoint children except a single declared separator.
    def visit(p):
        tag=p[0]
        if tag=="leaf":
            vs=set(p[1]);ks=set(p[2])
            assert vs and len(vs)==len(p[1]) and len(ks)==len(p[2])
            assert all(0<=v<n for v in vs) and all(0<=k<len(edges) for k in ks)
            assert all(edges[k][0] in vs and edges[k][1] in vs for k in ks)
            return vs,ks
        assert tag in ("product","separator")
        sep=p[1] if tag=="separator" else None
        children=p[2] if tag=="separator" else p[1]
        assert len(children)>=2
        vs=set();ks=set()
        for child in children:
            cv,ck=visit(child)
            assert not (ks&ck)
            if sep is not None:assert sep in cv and (not vs or vs&cv=={sep})
            else:assert not (vs&cv)
            vs|=cv;ks|=ck
        return vs,ks
    vs,ks=visit(node);assert vs==set(range(n)) and ks==set(range(len(edges)))

def signature(v,edges):
    return tuple(sorted(("out",p) for i,j,p in edges if i==v)+sorted(("in",p) for i,j,p in edges if j==v))
def shape(n,edges):
    return (n,tuple(sorted(p for _,_,p in edges)),tuple(sorted(signature(v,edges) for v in range(n))))

def schema_map(schema,vertices,ks,edges,m):
    local=[edges[k] for k in ks];n=len(vertices)
    old=tuple(tuple(e) for e in schema["edges"])
    m.charge("shape_checks")
    for _ in local:m.charge("shape_edges")
    for _ in vertices:m.charge("shape_roles")
    if shape(n,[(vertices.index(i),vertices.index(j),p) for i,j,p in local])!=shape(n,old):return None
    choices=[]
    for v in range(n):
        opts=[]
        for u in vertices:
            m.charge("role_checks")
            if signature(v,old)==signature(u,local):opts.append(u)
        choices.append(opts)
    target=defaultdict(list)
    for k in ks:m.charge("edge_slot_reads");target[edges[k]].append(k)
    for assignment in product(*choices):
        m.charge("mapping_attempts")
        if len(set(assignment))!=n:continue
        used=Counter();slots=[]
        for i,j,p in old:
            m.charge("edge_mapping_checks");e=(assignment[i],assignment[j],p);idx=used[e];used[e]+=1
            if idx>=len(target.get(e,())):break
            slots.append(target[e][idx])
        else:
            def instantiate(node):
                m.charge("instantiate_nodes")
                if node[0]=="leaf":
                    for _ in node[1]+node[2]:m.charge("instantiate_slots")
                    return ("leaf",tuple(sorted(assignment[v] for v in node[1])),tuple(slots[k] for k in node[2]))
                if node[0]=="separator":return ("separator",assignment[node[1]],tuple(instantiate(c) for c in node[2]))
                return ("product",tuple(instantiate(c) for c in node[1]))
            return instantiate(schema["plan"])
    return None

def components(n,edges,m):
    adj=[set() for _ in range(n)]
    for i,j,p in edges:m.charge("component_edges");adj[i].add(j);adj[j].add(i)
    todo=set(range(n));cs=[]
    while todo:
        v=min(todo);todo.remove(v);stack=[v];vs={v}
        while stack:
            a=stack.pop();m.charge("component_vertices")
            for b in sorted(adj[a]):
                m.charge("component_neighbors")
                if b in todo:todo.remove(b);vs.add(b);stack.append(b)
        ks=[]
        for k,(i,j,p) in enumerate(edges):
            m.charge("component_partition")
            if i in vs and j in vs:ks.append(k)
        cs.append((tuple(sorted(vs)),tuple(ks)))
    return cs

def acquired(n,edges,library,m):
    children=[]
    for vs,ks in components(n,edges,m):
        node=None
        for schema in library:
            m.charge("schema_reads")
            if schema["n"]!=len(vs):continue
            node=schema_map(schema,vs,ks,edges,m)
            if node is not None:m.charge("schema_hits");break
        if node is None:
            m.charge("schema_fallbacks");node=h.plan(vs,ks,edges,"separator",m)
        children.append(node)
    if len(children)>1:m.charge("schema_compositions")
    return children[0] if len(children)==1 else ("product",tuple(children))

def run(parts,edges,ix,mode,library,cap=None):
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        if mode=="acquired":node=acquired(n,edges,library,m)
        else:node=h.plan(tuple(range(n)),tuple(range(len(edges))),edges,"global" if mode=="global" else "separator",m)
        plan_work=m.total;plan_ns=perf_counter_ns()-t
        bindings=h.execute(node,ds,edges,ix,{},m);out={}
        for a in bindings:
            key=tuple(v for _,v in a)
            assert len(key)==n and key not in out
            fs=[]
            for i,v in enumerate(key):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in edges:
                m.charge("witness_reads");ws=ix.get((p,key[i]),{}).get(key[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[key]=tuple(fs)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,
            bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node
    except Exhausted:return {},False,dict(work=m.total),None

def train():
    schemas={};records=[]
    for seed in TRAIN:
        for kind in SHAPES:
            rows,roots,edges=fixture(seed,kind,False);ix,_,parts,truth=prepare(rows,roots,edges)
            out,ok,m,node=run(parts,edges,ix,"compiler",());assert ok and out==truth and truth
            validate(node,len(roots),edges)
            # Abstract verified execution trace into role slots and a procedure tree.
            key=canonical([len(roots),edges,node]).decode()
            if key not in schemas:schemas[key]=dict(n=len(roots),edges=edges,plan=node,support=0)
            schemas[key]["support"]+=1
            records.append(dict(seed=seed,kind=kind,verified_bindings=len(out),procedure_calls=m["procedure_calls"],plan_work=m["plan_work"]))
    library=[s for _,s in sorted(schemas.items()) if s["support"]>=2]
    return dict(v=1,training=list(TRAIN),schemas=library,precondition="exact directed typed constraint multigraph isomorphism",
                postcondition="complete ordered bindings and witness factors"),records

def load(skill):
    assert skill["v"]==1 and not set(skill["training"])&set(TEST)
    lib=[]
    for s in skill["schemas"]:
        assert s["support"]>=2 and 1<=s["n"]<=4
        edges=tuple(tuple(e) for e in s["edges"]);node=freeze_node(s["plan"])
        validate(node,s["n"],edges)
        lib.append(dict(n=s["n"],edges=edges,plan=node))
    return tuple(lib)

def test(skill):
    lib=load(skill);audit=Counter();tot=[{a:Counter() for a in ARMS} for _ in range(REPEATS)]
    strata={k:{a:Counter() for a in ARMS} for k in KINDS};records=[]
    for seed in TEST:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind,True);ix,adj,refs,truth=prepare(rows,roots,edges)
            if kind=="conflict":assert not truth
            for rep in range(REPEATS):
                ex=[SharedExplorer(adj,r) for r in roots];last=0
                for cap in CAPS:
                    packets=[x.advance(cap-last) for x in ex];last=cap
                    parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
                    expected=partial_truth(truth,parts);res={}
                    order=list(ARMS);Random(seed*31+cap+rep).shuffle(order)
                    for a in order:
                        out,ok,m,node=run(parts,edges,ix,a,lib);assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[a]=m;tot[rep][a].update(m)
                        if rep==0:validate(node,len(roots),edges)
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for a in ARMS:strata[kind][a].update(res[a])
                        records.append(dict(seed=seed,kind=kind,cap=cap,arms=res))
                assert complete and parts==refs
                if rep==0:
                    audit["cases"]+=1;audit["positive"]+=bool(truth);audit["final_bindings"]+=len(truth)
                    audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
                    out,ok,m,_=run(refs,edges,ix,"acquired",());assert ok and out==truth
                    audit["empty_library"]+=1
                    # Rename every entity, preserve evidence IDs, and re-evaluate independently.
                    names={v:"renamed-"+v for r in rows for v in (r["subject"],r["object"])}
                    renamed=[dict(r,subject=names[r["subject"]],object=names[r["object"]]) for r in rows]
                    ni,_,nr,nt=prepare(renamed,[names[r] for r in roots],edges)
                    assert nt=={tuple(names[v] for v in k):fs for k,fs in truth.items()}
                    out,ok,_,_=run(nr,edges,ni,"acquired",lib);assert ok and out==nt;audit["renamed"]+=1
                    for budget in (16,64,256):
                        out,ok,m,_=run(refs,edges,ix,"acquired",lib,budget)
                        assert m["work"]<=budget and (out==truth if ok else not out)
                        audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
                    eid=min(refs[0])[1][-1];old=next(r for r in rows if r["id"]==eid)
                    changed=rows+[dict(old,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
                    ni,_,nr,nt=prepare(changed,roots,edges)
                    out,ok,_,_=run(nr,edges,ni,"acquired",lib);assert ok and out==nt
                    audit["updates"]+=1;audit["changed_result"]+=nt!=truth
    # Corrupt each acquired schema by deleting an obligation; loading must reject it.
    for s in lib:
        try:validate(("leaf",tuple(range(s["n"])),tuple(range(len(s["edges"])-1))),s["n"],s["edges"])
        except AssertionError:audit["invalid_schema_rejected"]+=1
        else:raise AssertionError("incomplete schema accepted")
    summary={a:{k:median([r[a][k] for r in tot]) for k in sorted(set().union(*(set(r[a]) for r in tot)))} for a in ARMS}
    z=summary["acquired"];b=summary["compiler"];g=summary["global"]
    gate=dict(exact=True,abstention=True,renaming=True,updates=True,invalid_schema=True,
        schema_reuse=z.get("schema_hits",0)>0,composition=z.get("schema_compositions",0)>0,
        incompatible_fallback=z.get("schema_fallbacks",0)>0,work_vs_compiler=z["work"]<=.95*b["work"],
        work_vs_global=z["work"]<=.95*g["work"],latency_vs_compiler=z["ns"]<=.95*b["ns"],
        stratum_no_regression=all(v["acquired"]["work"]<=1.1*v["compiler"]["work"] for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=strata,rounds=tot,records=records,gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=digest(Path(__file__).read_bytes())
    if phase=="train":
        s,rec=train();s["source_sha256"]=source;p.write_bytes(canonical(s)+b"\n")
        result=dict(episodes=len(rec),schemas=len(s["schemas"]),records=rec)
    else:
        assert phase=="test";s=json.loads(p.read_bytes());assert s["source_sha256"]==source;result=test(s)
    result.update(protocol=PROTOCOL,phase=phase,source_sha256=source,skill_sha256=digest(p.read_bytes()),unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

