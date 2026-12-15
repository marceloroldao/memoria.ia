"""M16.12: exact subgoal recognition before separator selection; frozen-library transfer."""
from collections import Counter
from pathlib import Path
from random import Random
from statistics import median
from unittest.mock import patch
import json
from . import hybrid_role_mapper_gate as freeze
from . import third_generation_schema_gate as prev
from . import incremental_role_bijection_gate as inc
from . import acquired_hierarchical_schema_gate as a
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .compositional_procedures_gate import Meter

SEEDS=tuple(range(1612201,1612205))
KINDS=("g7_typed","g9_star","g7_g7","disjoint","cross_veto","typed_veto","conflict")
ARMS=("global","compiler","fixed","aware")
REPEATS=3
FROZEN="0d8891474fcdac062ffa19bd8ba6ebece147a26272cdd2a217a1d5d3322ec5a7"
POS={"g7_typed","g9_star","g7_g7"}

def aware(vs,ks,edges,lib,m,depth=0):
    # A cache is scoped to one plan, not to evidence or successive requests.
    cache={}
    def probe(v,k):
        key=(v,k);m.charge("probe_cache_reads")
        if key not in cache:cache[key]=lib.match(v,k,edges,m)
        return cache[key]
    def rec(vs,ks,depth):
        node,parents=probe(vs,ks)
        if node is not None:
            m.charge("selected_schema_hits")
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
        def scope(verts):
            ss=set(verts);slots=[]
            for k in ks:
                m.charge("plan_partition")
                if edges[k][0] in ss and edges[k][1] in ss:slots.append(k)
            return verts,tuple(slots)
        cs=components()
        if len(cs)>1:
            children=[rec(*scope(v),depth+1) for v in cs]
            return ("product",tuple(p for p,_ in children)),tuple(q for _,ps in children for q in ps)
        options=[]
        for v in vs if len(vs)>=3 else ():
            m.charge("separator_checks");gs=components(v)
            if len(gs)<=1:continue
            hints=[]
            for g in gs:m.charge("size_hint_reads");hints.append(lib.max_generation.get(len(g)+1,0))
            exact3=0;exact_other=0;scopes=None
            if 3 in hints:
                scopes=[scope(tuple(sorted(g+(v,)))) for g in gs]
                for s,hint in zip(scopes,hints):
                    if hint==3:
                        _,ps=probe(*s);exact3+=sum(g==3 for _,g in ps)
                if exact3:
                    for s,hint in zip(scopes,hints):
                        if hint and hint!=3:
                            _,ps=probe(*s);exact_other+=bool(ps)
            # Prefer a witnessed composition, then gen3 recovery, then unchanged size heuristic.
            rank=(-int(exact3 and exact3+exact_other>=2),-exact3,-exact_other,-sum(x>0 for x in hints),-sum(x>=2 for x in hints),max(map(len,gs)),-len(gs),v)
            options.append((rank,v,gs,scopes))
        if options:
            _,v,gs,scopes=min(options,key=lambda x:x[0]);m.charge("separator_splits")
            if scopes is None:scopes=[scope(tuple(sorted(g+(v,)))) for g in gs]
            children=[rec(*s,depth+1) for s in scopes]
            parents=tuple(q for _,ps in children for q in ps)
            if sum(bool(ps) for _,ps in children)>=2:
                m.charge("connected_compositions")
                if any(g==3 for _,g in parents):m.charge("gen3_compositions")
            return ("separator",v,tuple(p for p,_ in children)),parents
        m.charge("schema_fallbacks");return ("leaf",vs,ks),()
    return rec(vs,ks,depth)

def topology(kind,schemas):
    g7,g9=schemas[:2]
    first=g9 if kind=="g9_star" else g7
    second=(g7 if kind=="g7_g7" else next(s for s in schemas if s["generation"]==1 and s["n"]==4 and (any(p=="located_at" for _,_,p in s["edges"]) if kind!="g9_star" else all(p=="connected_to" for _,_,p in s["edges"]))))
    n=first["n"];es=list(first["edges"])
    # Attach at a non-articulation role, so the original child is a true separator branch.
    def peripheral(s):
        degree=Counter(v for i,j,_ in s["edges"] for v in (i,j))
        return min(degree,key=lambda v:(degree[v],v))
    anchor=peripheral(first); join=peripheral(second)
    if kind=="disjoint":
        mp={i:n+i for i in range(second["n"])};n+=second["n"]
    else:
        mp={join:anchor}
        for i in range(second["n"]):
            if i!=join:mp[i]=n;n+=1
    es.extend((mp[i],mp[j],p) for i,j,p in second["edges"])
    if kind=="cross_veto":
        # One universal connecting vertex defeats every articulation of the old block.
        bridge=next(v for v in mp.values() if v!=anchor)
        es.extend((bridge,v,prev.P) for v in range(n) if v!=bridge and (bridge,v,prev.P) not in es)
    if kind=="typed_veto":
        es[0]=(es[0][0],es[0][1],"belongs_to")
    return n,es

def fixture(seed,kind,schemas):
    n,edges=topology(kind,schemas);rng=Random(seed*197+sum(map(ord,kind)))
    def tok():return "n"+str(rng.getrandbits(96))
    roots=[tok() for _ in range(n)];ds=[[tok() for _ in range(2)] for _ in roots];rows=[]
    def add(s,p,o):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=1,namespace="main",id="e"+str(len(rows))+"-"+str(rng.getrandbits(64))))
    for root,domain in zip(roots,ds):
        for x in domain:
            mid=tok();add(root,prev.P,mid);add(mid,prev.TERMINAL,x)
    for k,(i,j,p) in enumerate(edges):
        if kind=="conflict" and k==0:continue
        for u,x in enumerate(ds[i]):
            if p!=prev.P:add(x,p,ds[j][u])
            else:
                for v,y in enumerate(ds[j]):
                    if u==v==0 or rng.random()<.35:add(x,p,y)
    perm=list(range(n));rng.shuffle(perm);mp={v:i for i,v in enumerate(perm)}
    roots=[roots[v] for v in perm];edges=[(mp[i],mp[j],p) for i,j,p in edges];rng.shuffle(edges);rng.shuffle(rows)
    return rows,roots,edges

def solve(parts,edges,ix,arm,lib,cap=None):
    if arm=="aware":
        with patch.object(prev,"plan",aware):return prev.solve(parts,edges,ix,arm,lib,cap)
    return prev.solve(parts,edges,ix,arm,lib,cap)

def main():
    schemas,sha=freeze.library();assert sha==FROZEN and len(schemas)==8
    lib=inc.Fast(schemas);audit=Counter();records=[];tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in KINDS}
    for seed in SEEDS:
        for kind in KINDS:
            rows,roots,edges=fixture(seed,kind,schemas);vs=tuple(range(len(roots)));ks=tuple(range(len(edges)))
            assert lib.match(vs,ks,edges,Meter())==(None,());audit["novel"]+=1
            ix,adj,refs,truth=prepare(rows,roots,edges)
            assert bool(truth)==(kind!="conflict")
            packets=[SharedExplorer(adj,r).advance(4) for r in roots]
            for phase,parts,complete in (("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)):
                expected=partial_truth(truth,parts);assert resolve(parts,edges,ix)[0]==expected
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+len(phase)).shuffle(order);res={};selected={}
                    for arm in order:
                        out,ok,m,node,parents=solve(parts,edges,ix,arm,lib)
                        assert ok and out==expected and status(out,complete) in ("incomplete",status(truth,True))
                        a.validate(node,len(roots),edges);res[arm]=m;tot[rep][arm].update(m)
                        selected[arm]=[list(x) for x in parents]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["proof_parity"]+=len(ARMS)
                        for arm in ARMS:strata[kind][arm].update(res[arm])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=res,selected=selected))
                        if phase=="full":
                            for arm in ("fixed","aware"):
                                nested=res[arm].get("nested_gen3_hits",0)>0
                                compose=res[arm].get("gen3_compositions",0)>0
                                audit[arm+"_nested"]+=nested;audit[arm+"_composed"]+=compose
                                if kind in POS:audit[arm+"_positive_composed"]+=compose
                                if kind in ("cross_veto","typed_veto"):audit[arm+"_veto_violations"]+=nested
                                if kind=="disjoint":audit[arm+"_disjoint_composed"]+=compose
            for cap in (16,64,256,1024):
                out,ok,m,_,_=solve(refs,edges,ix,"aware",lib,cap)
                assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,edges)
            out,ok,_,_,_=solve(nr,edges,ni,"aware",lib);assert ok and out==nt
            audit["updates"]+=1;audit["changed"]+=nt!=truth
            perm=list(reversed(range(len(edges))))
            out,ok,_,_,_=solve(refs,[edges[k] for k in perm],ix,"aware",lib)
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(edges))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
            out,ok,_,_,_=solve(refs,edges,ix,"aware",inc.Fast(()));assert ok and out==truth
            audit["empty_library"]+=1;audit["cases"]+=1
            audit["bindings"]+=len(truth);audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z,b,g=summary["aware"],summary["fixed"],summary["global"]
    gate=dict(exact=True,novel=audit["novel"]==audit["cases"],nested_transfer=audit["aware_positive_composed"]==len(POS)*len(SEEDS),
        improvement_in_composition=audit["aware_positive_composed"]>audit["fixed_positive_composed"],
        veto=audit["aware_veto_violations"]==0,disconnected=audit["aware_disjoint_composed"]==0,
        safe_budgets=True,updates=True,reordering=True,empty_library=True,
        work_vs_fixed=z["work"]<=.95*b["work"],latency_vs_fixed=z["ns"]<=.95*b["ns"],
        work_vs_global=z["work"]<=.95*g["work"],stratum_no_regression=all(v["aware"]["work"]<=1.1*v["fixed"]["work"] for v in strata.values()))
    result=dict(protocol="mcn-m16.12-exact-composition-transfer-v1",source_sha256=freeze.digest(Path(__file__).read_bytes()),
        library_sha256=sha,source_base="04252074178cf13eace1eeb1191e3ea11deb72d7",seeds=SEEDS,kinds=KINDS,repeats=REPEATS,
        audit=dict(audit),summary=summary,strata=strata,records=records,gate=gate,pass_gate=all(gate.values()),provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
