"""M16.13: lowlink separator discovery and admissible branch-and-bound ranking."""
from collections import Counter
from pathlib import Path
from random import Random
from statistics import median
from unittest.mock import patch
import json
from . import exact_composition_transfer_gate as prior
from . import third_generation_schema_gate as prev
from . import incremental_role_bijection_gate as inc
from . import acquired_hierarchical_schema_gate as a
from .multivariable_strategy_gate import prepare,partial_truth
from .conjunctive_goals_gate import SharedExplorer
from .generic_constraint_graph_gate import resolve,status
from .global_conjunctive_budget_gate import CUTOFF
from .compositional_procedures_gate import Meter

SEEDS=tuple(range(1613201,1613207))
ARMS=("global","fixed","aware","bounded")
REPEATS=3

def bounded(vs,ks,edges,lib,m,depth=0):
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
        # One lowlink traversal identifies all articulation vertices and components.
        tin={};low={};cuts=set();components=[]
        def dfs(v,parent,group):
            m.charge("lowlink_vertices");tin[v]=low[v]=len(tin);group.append(v);children=0
            for w in sorted(adj[v]):
                m.charge("lowlink_neighbors")
                if w==parent:continue
                if w in tin:low[v]=min(low[v],tin[w]);continue
                children+=1;dfs(w,v,group);low[v]=min(low[v],low[w])
                if parent is not None and low[w]>=tin[v]:cuts.add(v)
            if parent is None and children>1:cuts.add(v)
        for v in vs:
            if v not in tin:
                g=[];dfs(v,None,g);components.append(tuple(sorted(g)))
        def scopes(gs,sep=None):
            owner={}
            for i,g in enumerate(gs):
                for v in g:m.charge("partition_members");owner[v]=i
            slots=[[] for _ in gs]
            for k in ks:
                m.charge("plan_partition");u,v,_=edges[k]
                i=owner[v if u==sep else u];slots[i].append(k)
                assert v==sep or owner[v]==i
            return [(tuple(sorted(g+(sep,))) if sep is not None else g,tuple(s)) for g,s in zip(gs,slots)]
        if len(components)>1:
            ch=[rec(*s,depth+1) for s in scopes(components)]
            return ("product",tuple(p for p,_ in ch)),tuple(q for _,ps in ch for q in ps)
        def groups(skip):
            todo=set(vs)-{skip};out=[]
            while todo:
                v=min(todo);todo.remove(v);g=[v];stack=[v]
                while stack:
                    u=stack.pop();m.charge("plan_vertices")
                    for w in sorted(adj[u]):
                        m.charge("plan_neighbors")
                        if w in todo:todo.remove(w);g.append(w);stack.append(w)
                out.append(tuple(sorted(g)))
            return out
        options=[]
        for v in sorted(cuts):
            m.charge("separator_checks");gs=groups(v);assert len(gs)>1
            hints=[]
            for g in gs:m.charge("size_hint_reads");hints.append(lib.max_generation.get(len(g)+1,0))
            tail=(-sum(x>0 for x in hints),-sum(x>=2 for x in hints),max(map(len,gs)),-len(gs),v)
            h3=hints.count(3);ho=sum(0<x<3 for x in hints) if h3 else 0
            # Optimistic rank: every hinted branch matches. Never worse than actual rank.
            lb=(-int(h3>0 and h3+ho>=2),-h3,-ho)+tail
            options.append((lb,v,gs,hints,tail))
        best=None
        for lb,v,gs,hints,tail in sorted(options):
            m.charge("rank_bound_checks")
            if best is not None and lb>=best[0]:
                m.charge("pruned_separator_options");continue
            ss=None;e3=other=0
            if 3 in hints:
                ss=scopes(gs,v)
                for s,hint in zip(ss,hints):
                    if hint==3:
                        _,ps=probe(*s);e3+=sum(g==3 for _,g in ps)
                if e3:
                    for s,hint in zip(ss,hints):
                        if 0<hint<3:
                            _,ps=probe(*s);other+=bool(ps)
            rank=(-int(e3>0 and e3+other>=2),-e3,-other)+tail
            assert lb<=rank
            if best is None or rank<best[0]:best=(rank,v,gs,ss)
        if best is not None:
            _,v,gs,ss=best;m.charge("separator_splits")
            if ss is None:ss=scopes(gs,v)
            children=[rec(*s,depth+1) for s in ss]
            parents=tuple(q for _,ps in children for q in ps)
            if sum(bool(ps) for _,ps in children)>=2:
                m.charge("connected_compositions")
                if any(g==3 for _,g in parents):m.charge("gen3_compositions")
            return ("separator",v,tuple(p for p,_ in children)),parents
        m.charge("schema_fallbacks");return ("leaf",vs,ks),()
    return rec(vs,ks,depth)

def solve(parts,edges,ix,arm,lib,cap=None):
    if arm=="bounded":
        with patch.object(prev,"plan",bounded):return prev.solve(parts,edges,ix,arm,lib,cap)
    return prior.solve(parts,edges,ix,arm,lib,cap)

def main():
    schemas,sha=prior.freeze.library();assert sha==prior.FROZEN
    lib=inc.Fast(schemas);audit=Counter();records=[]
    tot=[{arm:Counter() for arm in ARMS} for _ in range(REPEATS)]
    strata={k:{arm:Counter() for arm in ARMS} for k in prior.KINDS}
    for seed in SEEDS:
        for kind in prior.KINDS:
            rows,roots,edges=prior.fixture(seed,kind,schemas);ix,adj,refs,truth=prepare(rows,roots,edges)
            assert bool(truth)==(kind!="conflict")
            packets=[SharedExplorer(adj,r).advance(4) for r in roots]
            for phase,parts,complete in (("partial",[p["proofs"] for p in packets],all(p["complete"] for p in packets)),("full",refs,True)):
                expected=partial_truth(truth,parts);assert resolve(parts,edges,ix)[0]==expected
                for rep in range(REPEATS):
                    order=list(ARMS);Random(seed*31+rep+len(phase)).shuffle(order)
                    results={};plans={};parents={}
                    for arm in order:
                        out,ok,m,node,ps=solve(parts,edges,ix,arm,lib)
                        assert ok and out==expected
                        a.validate(node,len(roots),edges);results[arm]=m;plans[arm]=node;parents[arm]=ps
                        tot[rep][arm].update(m)
                    assert plans["bounded"]==plans["aware"] and parents["bounded"]==parents["aware"]
                    if rep==0:
                        audit["checkpoints"]+=1;audit["proof_parity"]+=len(ARMS);audit["plan_parity"]+=1
                        audit["incomplete_checkpoints"]+=not complete
                        for arm in ARMS:strata[kind][arm].update(results[arm])
                        records.append(dict(seed=seed,kind=kind,phase=phase,arms=results,parents=parents))
                        if phase=="full":
                            for arm in ("fixed","aware","bounded"):
                                hit=results[arm].get("nested_gen3_hits",0)>0;comp=results[arm].get("gen3_compositions",0)>0
                                if kind in prior.POS:audit[arm+"_positive_composed"]+=comp
                                if kind in ("cross_veto","typed_veto"):assert not hit
                                if kind=="disjoint":assert not comp
            for cap in (16,64,256,1024,4096):
                out,ok,m,_,_=solve(refs,edges,ix,"bounded",lib,cap)
                assert m["work"]<=cap and (out==truth if ok else not out)
                audit["budget_checks"]+=1;audit["budget_incomplete"]+=not ok
            eid=min(refs[0])[1][-1];r=next(r for r in rows if r["id"]==eid)
            changed=rows+[dict(r,id="update-"+str(seed),object="changed-"+str(seed),epoch=CUTOFF)]
            ni,_,nr,nt=prepare(changed,roots,edges)
            out,ok,_,_,_=solve(nr,edges,ni,"bounded",lib);assert ok and out==nt
            audit["updates"]+=1;audit["changed"]+=nt!=truth
            perm=list(reversed(range(len(edges))))
            out,ok,_,_,_=solve(refs,[edges[k] for k in perm],ix,"bounded",lib)
            restored={k:fs[:len(roots)]+tuple(fs[len(roots)+perm.index(i)] for i in range(len(edges))) for k,fs in out.items()}
            assert ok and restored==truth;audit["reordered"]+=1
            out,ok,_,_,_=solve(refs,edges,ix,"bounded",inc.Fast(()));assert ok and out==truth
            audit["empty_library"]+=1;audit["cases"]+=1;audit["bindings"]+=len(truth)
            audit["factors"]+=sum(sum(map(len,fs)) for fs in truth.values())
    summary={arm:{k:median([r[arm][k] for r in tot]) for k in sorted(set().union(*(set(r[arm]) for r in tot)))} for arm in ARMS}
    z,b,f,g=(summary[k] for k in ("bounded","aware","fixed","global"))
    gate=dict(exact=True,identical_plan=True,positive_transfer=audit["bounded_positive_composed"]==len(prior.POS)*len(SEEDS),
        veto=True,abstention=True,updates=True,reorder=True,empty=True,
        work_vs_aware=z["work"]<=.95*b["work"],latency_vs_aware=z["ns"]<=.95*b["ns"],
        work_vs_fixed=z["work"]<=.95*f["work"],work_vs_global=z["work"]<=.95*g["work"],
        strata=all(v["bounded"]["work"]<=1.1*v["aware"]["work"] for v in strata.values()))
    print(json.dumps(dict(protocol="mcn-m16.13-bounded-separator-v1",source_sha256=prior.freeze.digest(Path(__file__).read_bytes()),
        library_sha256=sha,seeds=SEEDS,kinds=prior.KINDS,repeats=REPEATS,audit=audit,summary=summary,
        strata=strata,records=records,gate=gate,pass_gate=all(gate.values()),provider_calls=0),sort_keys=True))
if __name__=="__main__":main()
