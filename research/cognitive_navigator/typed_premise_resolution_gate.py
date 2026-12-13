"""M13.0: typed, bounded, evidence-conditioned reachability audit."""
from collections import Counter
from random import Random
import hashlib,json
from time import perf_counter_ns
from memoria_resolutiva.evidence_core import EvidenceCore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .longmemeval_retrieval_gate import VolatileObservations
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator

PROTOCOL="mcn-typed-premise-resolution-v1"
KINDS=("direct","chain","missing","conflict","historical","foreign","wrong_relation","cycle","bound")
ARMS=("unfiltered_core","typed_core","reference")
REL="located_at"
HOPS=4
SEEDS=range(130001,130017)

def fixture(seed,kind):
    rng=Random(seed*31+KINDS.index(kind))
    names=["n"+format(rng.getrandbits(64),"016x") for _ in range(30)]
    assert len(set(names))==len(names)
    a,b,c,d,e,f=names[:6]
    rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    cutoff=3
    if kind=="direct":add(a,REL,f)
    elif kind=="chain":
        add(a,REL,b);add(b,REL,c);add(c,REL,d);add(d,REL,f)
    elif kind=="missing":
        add(a,REL,b);add(c,REL,f)
    elif kind=="conflict":
        add(a,REL,b);add(b,REL,f,2);add(b,REL,c,2)
    elif kind=="historical":
        add(a,REL,b,1);add(b,REL,f,1);add(a,REL,c,4)
    elif kind=="foreign":
        add(a,REL,b);add(b,REL,f,1,"other")
    elif kind=="wrong_relation":
        add(a,REL,b);add(b,"connected_to",f)
    elif kind=="cycle":
        add(a,REL,b);add(b,REL,c);add(c,REL,a)
    elif kind=="bound":
        add(a,REL,b);add(b,REL,c);add(c,REL,d);add(d,REL,e);add(e,REL,f)
    for i in range(6,29):
        add(names[i],REL,names[i+1],rng.randrange(1,6))
        if i%3==0:add(names[i],"connected_to",f)
    rng.shuffle(rows)
    for i,r in enumerate(rows):r["id"]=f"premise-{i:03d}"
    return rows,a,f,cutoff

def active(rows,cutoff):
    # Independent relational specification: latest unique object in visible
    # location slot, conflict suppresses slot, missing slot stays unknown.
    out=[]
    for subject in sorted({r["subject"] for r in rows}):
        slot=[r for r in rows if r["namespace"]=="main" and r["predicate"]==REL and r["epoch"]<=cutoff and r["subject"]==subject]
        if not slot:continue
        latest=max(r["epoch"] for r in slot)
        current=[r for r in slot if r["epoch"]==latest]
        if len({r["object"] for r in current})==1:out.extend(current)
    return out

def reference(rows,source,target,cutoff):
    admissible=active(rows,cutoff)
    # Exhaustive bounded recursion; no calls into EvidenceCore or its indexes.
    def visit(node,seen,path):
        if node==target and path:return path
        if len(path)==HOPS:return None
        for r in admissible:
            if r["subject"]==node and r["object"] not in seen:
                result=visit(r["object"],seen|{r["object"]},path+[r["id"]])
                if result is not None:return result
        return None
    return visit(source,{source},[])

def proof_valid(proof,rows,source,target,cutoff):
    byid={r["id"]:r for r in active(rows,cutoff)}
    node=source;seen={source}
    if not 1<=len(proof)<=HOPS:return False
    for i in proof:
        r=byid.get(i)
        if r is None or r["subject"]!=node or r["object"] in seen:return False
        node=r["object"];seen.add(node)
    return node==target

def evaluate(seed,kind):
    rows,source,target,cutoff=fixture(seed,kind)
    # Explicit premises, not extracted language. Preserve exact raw observation
    # witnesses separately; canonical ingest is only a synthetic evidence adapter.
    raw=VolatileObservations()
    texts=[json.dumps(r,sort_keys=True,separators=(",",":")) for r in rows]
    oids=[ingest(raw,t,i) for i,t in enumerate(texts)]
    observations=raw.ordered_from();before=hashlib.sha256(json.dumps(observations,sort_keys=True).encode()).hexdigest()
    index=StructuralTrajectoryIndex();index.sync_observations(raw);snapshot=index.snapshot()
    tids={r.sequence:r.trajectory_id for r in snapshot}
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=observations,max_calls=128,max_rows=64,max_seconds=120)
    byid={r["id"]:i for i,r in enumerate(rows)}
    t=perf_counter_ns();ref=reference(rows,source,target,cutoff);ref_ns=perf_counter_ns()-t
    expected=ref is not None
    assert expected==(kind in ("direct","chain","historical"))
    results={}
    for arm in ARMS:
        if arm=="reference":proofs=[ref] if ref is not None else [];query_ns=ref_ns;build_ns=0
        else:
            t=perf_counter_ns();core=EvidenceCore()
            for i,r in enumerate(rows):
                if arm=="typed_core" and r["predicate"]!=REL:continue
                core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],source_text=texts[i],namespace=r["namespace"],epoch=r["epoch"])
            build_ns=perf_counter_ns()-t
            history=tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
            t=perf_counter_ns();result=core.infer_path(source,target,max_hops=HOPS,max_paths=5,namespace="main",epoch=cutoff);query_ns=perf_counter_ns()-t
            assert result.inferred==bool(result.paths)
            assert history==tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
            proofs=[list(p.evidence_ids) for p in result.paths]
            for p in result.paths:
                assert p.hops==len(p.evidence_ids) and p.nodes[0]==source and p.nodes[-1]==target
                for i,ev in enumerate(p.evidence_ids):
                    r=rows[byid[ev]]
                    assert (p.nodes[i],p.predicates[i],p.nodes[i+1])==(r["subject"],r["predicate"],r["object"])
        invalid=sum(not proof_valid(p,rows,source,target,cutoff) for p in proofs)
        for p in proofs:
            for ev in p:
                i=byid[ev];w=nav.witnesses(tids[i])
                assert w["status"]=="observed" and w["source_text"]==texts[i] and w["observation_id"]==oids[i]
        predicted=bool(proofs)
        results[arm]=dict(correct=int(predicted==expected),supported=int(predicted and not invalid),
            false_positive=int(predicted and not expected),miss=int(expected and not predicted),unresolved=int(not predicted),
            paths=len(proofs),invalid_proofs=invalid,build_ns=build_ns,query_ns=query_ns)
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    # A missing path is unresolved within explicit bounds, not a negative fact.
    return dict(seed=seed,kind=kind,expected=int(expected),records=len(rows),arms=results)

def main():
    cases=[evaluate(seed,kind) for seed in SEEDS for kind in KINDS]
    assert len(cases)==144 and len({(r["seed"],r["kind"]) for r in cases})==144
    def summarize(rs):
        return dict(cases=len(rs),expected_supported=sum(r["expected"] for r in rs),records=sum(r["records"] for r in rs),
            arms={a:{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a]} for a in ARMS})
    summary={"all":summarize(cases),**{k:summarize([r for r in cases if r["kind"]==k]) for k in KINDS}}
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,logical_memory_unchanged=True,summary=summary),sort_keys=True))

if __name__=="__main__":main()
