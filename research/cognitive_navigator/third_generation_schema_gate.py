"""M16.9: third-generation acquisition with exact indexed recognition and provenance."""
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
from statistics import median
from time import perf_counter_ns
from random import Random
import json,sys
from . import acquired_hierarchical_schema_gate as a
from . import cumulative_composite_schema_gate as prev
from . import indexed_schema_recognition_gate as idx
from . import hierarchical_decomposition_gate as h
from . import connected_schema_composition_gate as old
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,status
from .compositional_procedures_gate import Meter,Exhausted
from .global_conjunctive_budget_gate import CUTOFF
from .variable_route_discovery_gate import TERMINAL

PROTOCOL="mcn-third-generation-schema-v1"
TRAIN=tuple(range(169101,169109))
TEST=tuple(range(169201,169207))
TRAIN_KINDS=("nested_second","nested_pair")
KINDS=TRAIN_KINDS+("novel_triangle","novel_chain","two_triangles","typed_triangle","unknown","cross","conflict","historical")
ARMS=("global","compiler","second","third")
REPEATS=3
P="connected_to"
LIMIT=16
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return sha256(x).hexdigest()
def sid(s):return digest(canonical([s["n"],s["edges"],s["plan"],s["generation"]]))

def fixture(seed,kind):
    if kind not in ("novel_triangle","novel_chain"):return prev.fixture(seed,kind)
    # Novel connected supergoal: known triple-triangle block plus triangle or chain.
    n,edges=prev.topology("nested_second");w,local=a.topology("triangle3" if kind=="novel_triangle" else "chain3")
    mapping=[n-1]+list(range(n,n+w-1));edges=edges+[(mapping[i],mapping[j],p) for i,j,p in local];n+=w-1
    rng=Random(seed*197+sum(map(ord,kind)))
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)];ds=[[tok() for _ in range(2)] for _ in roots];rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,P,mid);add(mid,TERMINAL,x)
    for i,j,p in edges:
        for u,x in enumerate(ds[i]):
            for v,y in enumerate(ds[j]):
                if u==v==0 or rng.random()<.35:add(x,p,y)
    perm=list(range(n));rng.shuffle(perm);mp={v:i for i,v in enumerate(perm)}
    roots=[roots[v] for v in perm];edges=[(mp[i],mp[j],p) for i,j,p in edges];rng.shuffle(edges);rng.shuffle(rows)
    return rows,roots,edges

class Indexed:
    def __init__(self,schemas):
        self.lib=idx.Library(LIMIT);m=Meter();t=perf_counter_ns()
        self.ids={};self.byid={};self.max_generation={}
        for s in schemas:
            assert self.lib.admit(s,m)=="admitted"
            item=self.lib.items[-1];ident=sid(item);self.ids[id(item)]=ident;self.byid[ident]=item
            self.max_generation[item["n"]]=max(item["generation"],self.max_generation.get(item["n"],0))
        self.build=dict(work=m.total,ns=perf_counter_ns()-t,entries=len(self.lib.items),buckets=len(self.lib.buckets))
    def match(self,vs,ks,edges,m):
        k=idx.key(vs,ks,edges,m);m.charge("bucket_lookups")
        for s in self.lib.buckets.get(k,()):
            m.charge("schema_reads");m.charge("exact_match_calls")
            node=a.schema_map(s,vs,ks,edges,m)
            if node is not None:
                m.charge("schema_hits");m.charge("gen"+str(s["generation"])+"_hits")
                return node,((self.ids[id(s)],s["generation"]),)
            m.charge("collision_rejects")
        return None,()

def plan(vs,ks,edges,lib,m,depth=0):
    node,parents=lib.match(vs,ks,edges,m)
    if node is not None:
        if depth and parents[0][1]==3:m.charge("nested_gen3_hits")
        return node,parents
    adj={v:set() for v in vs}
    for k in ks:
        m.charge("plan_edges");i,j,_=edges[k];adj[i].add(j);adj[j].add(i)
    def components(skip=None):
        todo=set(vs)-{skip};res=[]
        while todo:
            v=min(todo);todo.remove(v);group={v};stack=[v]
            while stack:
                u=stack.pop();m.charge("plan_vertices")
                for w in sorted(adj[u]):
                    m.charge("plan_neighbors")
                    if w in todo:todo.remove(w);group.add(w);stack.append(w)
            res.append(tuple(sorted(group)))
        return res
    def sub(verts):
        ss=set(verts);slots=[]
        for k in ks:
            m.charge("plan_partition")
            if edges[k][0] in ss and edges[k][1] in ss:slots.append(k)
        return plan(verts,tuple(slots),edges,lib,m,depth+1)
    cs=components()
    if len(cs)>1:
        children=[sub(v) for v in cs]
        return ("product",tuple(p for p,_ in children)),tuple(q for _,ps in children for q in ps)
    options=[]
    for v in vs if len(vs)>=3 else ():
        m.charge("separator_checks");gs=components(v)
        if len(gs)>1:
            hints=[]
            for g in gs:m.charge("size_hint_reads");hints.append(lib.max_generation.get(len(g)+1,0))
            options.append((-sum(x>0 for x in hints),-sum(x>=2 for x in hints),max(map(len,gs)),-len(gs),v,gs))
    if options:
        _,_,_,_,v,gs=min(options);m.charge("separator_splits")
        children=[sub(tuple(sorted(g+(v,)))) for g in gs]
        parents=tuple(q for _,ps in children for q in ps)
        if sum(bool(ps) for _,ps in children)>=2:
            m.charge("connected_compositions")
            if any(g==2 for _,g in parents):m.charge("gen2_compositions")
            if any(g==3 for _,g in parents):m.charge("gen3_compositions")
        return ("separator",v,tuple(p for p,_ in children)),parents
    m.charge("schema_fallbacks");return ("leaf",vs,ks),()

def solve(parts,edges,ix,arm,lib,cap=None):
    if arm in ("global","compiler"):
        out,ok,m,node=old.solve(parts,edges,ix,arm,(),cap);return out,ok,m,node,()
    m=Meter(cap);t=perf_counter_ns()
    try:
        grouped=[groups(p) for p in parts];ds=[tuple(sorted(g)) for g in grouped];n=len(ds)
        for p in parts:
            for _ in p:m.charge("input_proofs")
        node,parents=plan(tuple(range(n)),tuple(range(len(edges))),edges,lib,m)
        def charge(q):
            m.charge("contract_nodes")
            if q[0]=="leaf":
                for _ in q[1]+q[2]:m.charge("contract_slots")
            else:
                for ch in (q[2] if q[0]=="separator" else q[1]):charge(ch)
        charge(node);a.validate(node,n,edges);plan_work=m.total;plan_ns=perf_counter_ns()-t
        out={}
        for row in h.execute(node,ds,edges,ix,{},m):
            k=tuple(v for _,v in row);assert len(k)==n and k not in out;fs=[]
            for i,v in enumerate(k):m.charge("witness_reads");fs.append(set(grouped[i][v]))
            for i,j,p in edges:
                m.charge("witness_reads");ws=ix.get((p,k[i]),{}).get(k[j]);assert ws;fs.append(set(ws))
            m.charge("result_emissions");out[k]=tuple(fs)
        return out,True,dict(m.m,work=m.total,plan_work=plan_work,plan_ns=plan_ns,ns=perf_counter_ns()-t,bindings=len(out),factors=sum(sum(map(len,fs)) for fs in out.values())),node,parents
    except Exhausted:return {},False,dict(work=m.total),None,()

def train(base):
    lib=Indexed(base);candidates=[];audit=Counter();records=[]
    for seed in TRAIN:
        for kind in TRAIN_KINDS:
            rows,roots,edges=fixture(seed,kind);ix,_,parts,truth=prepare(rows,roots,edges)
            out,ok,m,node,parents=solve(parts,edges,ix,"second",lib);assert ok and out==truth and truth
            audit["episodes"]+=1
            if not m.get("gen2_compositions",0):
                audit["nonqualifying"]+=1;continue
            assert len(parents)>=2 and any(g==2 for _,g in parents)
            a.validate(node,len(roots),edges);meter=Meter();found=None
            for s in list(base)+candidates:
                if s["n"]!=len(roots):continue
                if a.schema_map(s,tuple(range(len(roots))),tuple(range(len(edges))),edges,meter) is not None:
                    found=s;break
            audit["admission_match_work"]+=meter.total
            if found is None:
                candidate=dict(n=len(roots),edges=edges,plan=node,generation=3,support=1,
                               parents=[dict(id=i,generation=g) for i,g in parents])
                candidate["id"]=sid(candidate);candidates.append(candidate)
            else:
                audit["redundant"]+=1
                if found["generation"]==3:found["support"]+=1
            audit["verified_compositions"]+=1
            records.append(dict(seed=seed,kind=kind,parents=[dict(id=i,generation=g) for i,g in parents],bindings=len(out),gen2_compositions=m["gen2_compositions"]))
    schemas=[s for s in candidates if s["support"]>=2]
    audit["admitted"]+=len(schemas);audit["insufficient_support"]+=len(candidates)-len(schemas)
    return schemas,dict(audit),records

def load(skill,base,base_sha):
    assert skill["v"]==1 and skill["base_sha256"]==base_sha and not set(skill["training"])&set(TEST)
    parents={sid(s):s["generation"] for s in base};out=[]
    for s in skill["schemas"]:
        assert s["generation"]==3 and s["support"]>=2 and s["id"]==sid(s)
        assert len(s["parents"])>=2 and any(p["generation"]==2 for p in s["parents"])
        assert all(parents.get(p["id"])==p["generation"] for p in s["parents"])
        e=tuple(tuple(x) for x in s["edges"]);node=a.freeze_node(s["plan"]);a.validate(node,s["n"],e)
        out.append(dict(n=s["n"],edges=e,plan=node,generation=3))
    return tuple(out)+base

def collision_control():
    # Same typed degree signatures, different component structures. Test separately.
    def graph(lengths):
        edges=[];start=0
        for n in lengths:
            edges.extend((start+i,start+(i+1)%n,P) for i in range(n));start+=n
        return tuple(edges)
    schemas=[]
    for lens in ((3,3),(4,2),(2,2,2)):
        es=graph(lens);schemas.append(dict(n=6,edges=es,plan=h.plan(tuple(range(6)),tuple(range(6)),es,"separator",Meter()),generation=0))
    lib=Indexed(schemas);es=graph((6,));m=Meter();node,_=lib.match(tuple(range(6)),tuple(range(6)),es,m)
    assert node is None and m.m["collision_rejects"]==3
    try:lib.match(tuple(range(6)),tuple(range(6)),es,Meter(64))
    except Exhausted:pass
    else:raise AssertionError("expected exhaustion")
    return dict(bucket_size=3,rejected=3,work=m.total,mapping_attempts=m.m["mapping_attempts"],budget_refusal=True)

def test(base,expanded):
    libs={"second":Indexed(base),"third":Indexed(expanded)}
    audit=Counter();tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS};records=[]
    for seed in TEST:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind);ix,adj,refs,truth=prepare(rows,roots,edges)
            if kind=="conflict":assert not truth
            ex=[SharedExplorer(adj,r) for r in roots];packets=[x.advance(4) for x in ex]
            states=[("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)]
            for phase,parts,complete in states:
                expected=partial_truth(truth,parts);assert resolve(parts,edges,ix)[0]==expected
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+len(phase)).shuffle(order);res={}
                    for arm in order:
                        out,ok,m,node,_=solve(parts,edges,ix,arm,libs.get(arm));assert ok and out==expected
                        assert status(out,complete) in ("incomplete",status(truth,True))
                        res[arm]=m;tot[rep][arm].update(m)
                        if rep==0:a.validate(node,len(roots),edges)
                    if rep==0:
                        audit["checkpoints"]+=1;audit["incomplete"]+=not complete
                        for arm in ARMS:strata[kind][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=res))
                        if phase=="full":
                            audit["gen3_cases"]+=res["third"].get("gen3_hits",0)>0
                            audit["nested_gen3_cases"]+=res["third"].get("nested_gen3_hits",0)>0
                            audit["gen3_composition_cases"]+=res["third"].get("gen3_compositions",0)>0
            audit["cases"]+=1;audit["positive"]+=bool(truth);audit["final_bindings"]+=len(truth)
            audit["final_factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
            for cap in (16,64,256):
                out,ok,m,_,_=solve(refs,edges,ix,"third",libs["third"],cap)
                assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            out,ok,_,_,_=solve(refs,edges,ix,"third",Indexed(()));assert ok and out==truth;audit["empty_library"]+=1
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,edges)
            out,ok,_,_,_=solve(nr,edges,ni,"third",libs["third"]);assert ok and out==nt
            audit["updates"]+=1;audit["changed_result"]+=nt!=truth
            perm=list(reversed(range(len(edges))))
            out,ok,_,_,_=solve(refs,[edges[k] for k in perm],ix,"third",libs["third"])
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(edges))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z=summary["third"];b=summary["second"];g=summary["global"]
    collision=collision_control()
    gate=dict(exact=True,abstention=True,updates=True,reordered=True,empty_library=True,collision=True,
        gen3_reuse=audit["gen3_cases"]>0,nested_reuse=audit["nested_gen3_cases"]>0,
        gen3_composition=audit["gen3_composition_cases"]>0,
        work_vs_second=z["work"]<=.95*b["work"],latency_vs_second=z["ns"]<=.95*b["ns"],
        work_vs_global=z["work"]<=.95*g["work"],
        stratum_no_regression=all(v["third"]["work"]<=1.1*v["second"]["work"] for v in strata.values()))
    return dict(audit=dict(audit),summary=summary,strata=strata,rounds=tot,records=records,collision=collision,
                build={k:v.build for k,v in libs.items()},gate=gate,pass_gate=all(gate.values()),repeats=REPEATS)

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=digest(Path(__file__).read_bytes());base,base_sha=idx.library_data()
    if phase=="train":
        schemas,audit,records=train(base)
        skill=dict(v=1,source_sha256=source,base_sha256=base_sha,training=list(TRAIN),schemas=schemas)
        p.write_bytes(canonical(skill)+b"\n");r=dict(audit=audit,records=records,support=[s["support"] for s in schemas])
    else:
        assert phase=="test";skill=json.loads(p.read_bytes());assert skill["source_sha256"]==source
        expanded=load(skill,base,base_sha)
        # Independently reject missing obligations and unknown parent IDs before use.
        mutations=Counter()
        for j,s in enumerate(skill["schemas"]):
            for kind in ("missing_edge","unknown_parent"):
                bad=json.loads(json.dumps(skill));item=bad["schemas"][j]
                if kind=="missing_edge":item["plan"]=["leaf",list(range(s["n"])),list(range(len(s["edges"])-1))];item["id"]=sid(item)
                else:item["parents"][0]["id"]="0"*64
                try:load(bad,base,base_sha)
                except AssertionError:mutations[kind]+=1
                else:raise AssertionError("bad library accepted")
        r=test(base,expanded);r["mutations"]=dict(mutations)
    r.update(protocol=PROTOCOL,phase=phase,source_sha256=source,base_sha256=base_sha,skill_sha256=digest(p.read_bytes()),unsafe=0,provider_calls=0)
    print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()

