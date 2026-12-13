"""M13.1: discover unknown endpoints of explicit typed relation sequences."""
import hashlib,json
from collections import defaultdict
from random import Random
from time import perf_counter_ns
from memoria_resolutiva.evidence_core import EvidenceCore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .longmemeval_retrieval_gate import VolatileObservations
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator

PROTOCOL="mcn-typed-endpoint-discovery-v1"
KINDS=("direct","chain","ambiguous","convergent","conflict","missing","historical","updated","foreign","wrong_relation","cycle","exact_length","duplicate")
SEEDS=range(131001,131017)
ARMS=("untyped","typed","reference")
SINGLE=frozenset(("belongs_to","located_at","has_voltage"))

def fixture(seed,kind):
    rng=Random(seed*31+KINDS.index(kind))
    names=["n"+format(rng.getrandbits(64),"016x") for _ in range(32)]
    assert len(set(names))==len(names)
    a,b,c,d,e=names[:5];rows=[];cutoff=3
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    if kind=="direct":
        goal=("located_at",);add(a,"located_at",b)
    elif kind=="chain":
        goal=("belongs_to","located_at","has_voltage")
        add(a,"belongs_to",b);add(b,"located_at",c);add(c,"has_voltage",d)
    elif kind in ("ambiguous","convergent"):
        goal=("connected_to","located_at")
        add(a,"connected_to",b);add(a,"connected_to",c)
        add(b,"located_at",d);add(c,"located_at",e if kind=="ambiguous" else d)
    elif kind=="conflict":
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b,2);add(a,"belongs_to",c,2)
        add(b,"located_at",d);add(c,"located_at",e)
    elif kind=="missing":
        goal=("belongs_to","located_at","has_voltage")
        add(a,"belongs_to",b);add(c,"has_voltage",d)
    elif kind in ("historical","updated"):
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b,1);add(a,"belongs_to",c,4)
        add(b,"located_at",d);add(c,"located_at",e)
        if kind=="updated":cutoff=5
    elif kind=="foreign":
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b);add(b,"located_at",d,1,"other")
    elif kind=="wrong_relation":
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b);add(b,"connected_to",d)
    elif kind=="cycle":
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b);add(b,"located_at",a)
    elif kind=="exact_length":
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b)
    elif kind=="duplicate":
        goal=("belongs_to","located_at")
        add(a,"belongs_to",b);add(a,"belongs_to",b);add(b,"located_at",d)
    for i in range(6,31):
        add(names[i],rng.choice(("belongs_to","located_at","has_voltage","connected_to")),names[i+1],rng.randrange(1,6))
        if i%4==0:add(names[i],"connected_to",names[i+1],2,"other")
    rng.shuffle(rows)
    for i,r in enumerate(rows):r["id"]=f"premise-{i:03d}"
    return rows,a,goal,cutoff

def reference_active(rows,cutoff):
    # Independent specification: visible latest epoch for each subject/predicate,
    # suppress contradictory single-valued slots; retain all duplicate witnesses.
    visible=[r for r in rows if r["namespace"]=="main" and r["epoch"]<=cutoff]
    result=[]
    for r in visible:
        slot=[x for x in visible if (x["subject"],x["predicate"])==(r["subject"],r["predicate"])]
        if any(x["epoch"]>r["epoch"] for x in slot):continue
        if r["predicate"] in SINGLE and len({x["object"] for x in slot if x["epoch"]==r["epoch"]})>1:continue
        result.append(r)
    return result

def reference(rows,source,goal,cutoff):
    admitted=reference_active(rows,cutoff)
    # Relational join, deliberately independent of EvidenceCore and DFS.
    partial=[((source,),())]
    for predicate in goal:
        partial=[(nodes+(r["object"],),ids+(r["id"],)) for nodes,ids in partial for r in admitted
                 if r["subject"]==nodes[-1] and r["predicate"]==predicate and r["object"] not in nodes]
    return {(nodes[-1],ids) for nodes,ids in partial}

def discover(active,source,goal,typed):
    adjacency=defaultdict(list)
    for edge in active:adjacency[edge.subject].append(edge)
    results=set()
    stack=[(source,(source,),())]
    while stack:
        node,nodes,ids=stack.pop()
        if len(ids)==len(goal):
            results.add((node,ids));continue
        for edge in adjacency[node]:
            if edge.object in nodes:continue
            if typed and edge.predicate!=goal[len(ids)]:continue
            stack.append((edge.object,nodes+(edge.object,),ids+(edge.evidence_id,)))
    return results

def proof_valid(proof,rows,source,goal,cutoff):
    endpoint,ids=proof
    if len(ids)!=len(goal):return False
    admitted={r["id"]:r for r in reference_active(rows,cutoff)}
    node=source;seen={source}
    for pred,eid in zip(goal,ids):
        r=admitted.get(eid)
        if r is None or r["subject"]!=node or r["predicate"]!=pred or r["object"] in seen:return False
        node=r["object"];seen.add(node)
    return endpoint==node

def status(proofs):
    n=len({endpoint for endpoint,_ in proofs})
    return "unresolved" if n==0 else "unique" if n==1 else "ambiguous"

def evaluate(seed,kind):
    rows,source,goal,cutoff=fixture(seed,kind)
    texts=[json.dumps(r,sort_keys=True,separators=(",",":")) for r in rows]
    raw=VolatileObservations();oids=[ingest(raw,t,i) for i,t in enumerate(texts)]
    observations=raw.ordered_from();before=hashlib.sha256(json.dumps(observations,sort_keys=True).encode()).hexdigest()
    index=StructuralTrajectoryIndex();index.sync_observations(raw);snapshot=index.snapshot()
    tids={r.sequence:r.trajectory_id for r in snapshot}
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=observations,max_calls=128,max_rows=64,max_seconds=120)
    byid={r["id"]:i for i,r in enumerate(rows)}
    core=EvidenceCore()
    for i,r in enumerate(rows):
        core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],source_text=texts[i],namespace=r["namespace"],epoch=r["epoch"])
    history=tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    t=perf_counter_ns();active=core.active_edges(namespace="main",epoch=cutoff);projection_ns=perf_counter_ns()-t
    t=perf_counter_ns();ref=reference(rows,source,goal,cutoff);ref_ns=perf_counter_ns()-t
    expected=status(ref)
    assert expected==("ambiguous" if kind=="ambiguous" else "unique" if kind in ("direct","chain","convergent","historical","updated","duplicate") else "unresolved")
    ref_ends={j for j,_ in ref}
    results={}
    for arm in ARMS:
        if arm=="reference":proofs=ref;elapsed=ref_ns
        else:
            t=perf_counter_ns();proofs=discover(active,source,goal,typed=arm=="typed");elapsed=perf_counter_ns()-t
        ends={j for j,_ in proofs}
        invalid=sum(not proof_valid(p,rows,source,goal,cutoff) for p in proofs)
        for _,path in sorted(proofs):
            for eid in path:
                i=byid[eid];w=nav.witnesses(tids[i])
                assert w["status"]=="observed" and w["source_text"]==texts[i] and w["observation_id"]==oids[i]
        results[arm]=dict(status_correct=int(status(proofs)==expected),endpoints_exact=int(ends==ref_ends),
            proofs_exact=int(proofs==ref),invalid_proofs=invalid,proofs=len(proofs),extra_endpoints=len(ends-ref_ends),
            missed_endpoints=len(ref_ends-ends),unique=int(status(proofs)=="unique"),
            ambiguous=int(status(proofs)=="ambiguous"),unresolved=int(status(proofs)=="unresolved"),query_ns=elapsed)
    assert history==tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    return dict(seed=seed,kind=kind,records=len(rows),expected=expected,projection_ns=projection_ns,arms=results)

def main():
    cases=[evaluate(s,k) for s in SEEDS for k in KINDS]
    assert len(cases)==208 and len({(r["seed"],r["kind"]) for r in cases})==208
    def summarize(rs):
        return dict(cases=len(rs),records=sum(r["records"] for r in rs),projection_ns=sum(r["projection_ns"] for r in rs),
            expected={k:sum(r["expected"]==k for r in rs) for k in ("unique","ambiguous","unresolved")},
            arms={a:{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a]} for a in ARMS})
    summary={"all":summarize(cases),**{k:summarize([r for r in cases if r["kind"]==k]) for k in KINDS}}
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,logical_memory_unchanged=True,summary=summary),sort_keys=True))

if __name__=="__main__":main()
