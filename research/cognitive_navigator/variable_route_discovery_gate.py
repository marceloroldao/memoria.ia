"""M13.2: variable-length typed transit routes to an unknown terminal property."""
import hashlib,json
from collections import defaultdict
from random import Random
from time import perf_counter_ns
from memoria_resolutiva.evidence_core import EvidenceCore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .longmemeval_retrieval_gate import VolatileObservations
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-variable-route-discovery-v1"
KINDS=("direct","chain","mixed_order","ambiguous","convergent","conflict","missing","historical","updated","foreign","wrong_transit","cycle","bound","terminal_stop","duplicate")
SEEDS=range(132001,132017)
ARMS=("untyped_transit","typed","reference")
TRANSIT=frozenset(("belongs_to","connected_to","located_at"))
TERMINAL="has_voltage"
MAX_HOPS=4

def fixture(seed,kind):
    rng=Random(seed*31+KINDS.index(kind))
    n=["n"+format(rng.getrandbits(64),"016x") for _ in range(36)]
    assert len(set(n))==len(n)
    a,b,c,d,e,f,g=n[:7];rows=[];cutoff=3
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    if kind=="direct":add(a,TERMINAL,f)
    elif kind in ("chain","mixed_order"):
        predicates=("belongs_to","located_at","connected_to") if kind=="chain" else ("connected_to","belongs_to","located_at")
        for s,p,o in zip((a,b,c),predicates,(b,c,d)):add(s,p,o)
        add(d,TERMINAL,f)
    elif kind in ("ambiguous","convergent"):
        add(a,"connected_to",b);add(a,"connected_to",c)
        add(b,TERMINAL,f);add(c,"located_at",d);add(d,TERMINAL,g if kind=="ambiguous" else f)
    elif kind=="conflict":
        add(a,"belongs_to",b,2);add(a,"belongs_to",c,2);add(b,TERMINAL,f);add(c,TERMINAL,g)
    elif kind=="missing":add(a,"connected_to",b);add(c,TERMINAL,f)
    elif kind in ("historical","updated"):
        add(a,"belongs_to",b);add(a,"belongs_to",c,4);add(b,TERMINAL,f);add(c,TERMINAL,g)
        if kind=="updated":cutoff=5
    elif kind=="foreign":add(a,"connected_to",b);add(b,TERMINAL,f,1,"other")
    elif kind=="wrong_transit":add(a,"mentions",b);add(b,TERMINAL,f)
    elif kind=="cycle":
        add(a,"connected_to",b);add(b,"located_at",a);add(b,"belongs_to",c);add(c,TERMINAL,f)
    elif kind=="bound":
        for s,o in zip((a,b,c,d),(b,c,d,e)):add(s,"connected_to",o)
        add(e,TERMINAL,f)
    elif kind=="terminal_stop":
        add(a,TERMINAL,b);add(b,"connected_to",c);add(c,TERMINAL,f)
    elif kind=="duplicate":
        add(a,"connected_to",b);add(a,"connected_to",b);add(b,TERMINAL,f)
    # Reachable distractor has no terminal property; separate irrelevant graph.
    add(a,"connected_to",n[7]);add(n[7],"located_at",n[8])
    for i in range(9,35):
        add(n[i],rng.choice(tuple(sorted(TRANSIT|{TERMINAL,"mentions"}))),n[i+1],rng.randrange(1,6))
    rng.shuffle(rows)
    for i,r in enumerate(rows):r["id"]=f"premise-{i:03d}"
    return rows,a,cutoff

def discover(edges,source,transit,terminal,limit,typed):
    adjacency=defaultdict(list)
    for e in edges:adjacency[e.subject].append(e)
    stack=[(source,(source,),())];out=set();expanded=0
    while stack:
        node,nodes,ids=stack.pop()
        if len(ids)>=limit:continue
        for e in adjacency[node]:
            expanded+=1
            if e.object in nodes:continue
            path=ids+(e.evidence_id,)
            if e.predicate==terminal:
                out.add((e.object,path));continue
            if not typed or e.predicate in transit:
                stack.append((e.object,nodes+(e.object,),path))
    return out,expanded

def reference(rows,source,cutoff,transit,terminal,limit):
    admitted=reference_active(rows,cutoff)
    partial=[((source,),())];out=set()
    for _ in range(limit):
        out.update((r["object"],ids+(r["id"],)) for nodes,ids in partial for r in admitted
                   if r["subject"]==nodes[-1] and r["predicate"]==terminal and r["object"] not in nodes)
        partial=[(nodes+(r["object"],),ids+(r["id"],)) for nodes,ids in partial for r in admitted
                 if r["subject"]==nodes[-1] and r["predicate"] in transit and r["object"] not in nodes]
    return out

def proof_valid(proof,admitted,source,transit,terminal,limit):
    dest,ids=proof
    if not 1<=len(ids)<=limit:return False
    node=source;seen={source}
    for i,eid in enumerate(ids):
        r=admitted.get(eid)
        if r is None or r["subject"]!=node or r["object"] in seen:return False
        if i==len(ids)-1:
            if r["predicate"]!=terminal:return False
        elif r["predicate"] not in transit:return False
        node=r["object"];seen.add(node)
    return node==dest

def status(proofs):
    n=len({e for e,_ in proofs})
    return "unique" if n==1 else "ambiguous" if n>1 else "unresolved"

def evaluate(seed,kind):
    rows,source,cutoff=fixture(seed,kind)
    texts=[json.dumps(r,sort_keys=True,separators=(",",":")) for r in rows]
    raw=VolatileObservations();oids=[ingest(raw,t,i) for i,t in enumerate(texts)]
    obs=raw.ordered_from();before=hashlib.sha256(json.dumps(obs,sort_keys=True).encode()).hexdigest()
    index=StructuralTrajectoryIndex();index.sync_observations(raw);snapshot=index.snapshot()
    tids={r.sequence:r.trajectory_id for r in snapshot}
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=obs,max_calls=128,max_rows=64,max_seconds=120)
    byid={r["id"]:i for i,r in enumerate(rows)}
    core=EvidenceCore()
    for i,r in enumerate(rows):
        core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],source_text=texts[i],namespace=r["namespace"],epoch=r["epoch"])
    history=tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    t=perf_counter_ns();active=core.active_edges(namespace="main",epoch=cutoff);projection_ns=perf_counter_ns()-t
    t=perf_counter_ns();ref=reference(rows,source,cutoff,TRANSIT,TERMINAL,MAX_HOPS);ref_ns=perf_counter_ns()-t
    expected=status(ref)
    assert expected==("ambiguous" if kind=="ambiguous" else "unresolved" if kind in ("conflict","missing","foreign","wrong_transit","bound") else "unique")
    ref_ends={e for e,_ in ref};admitted={r["id"]:r for r in reference_active(rows,cutoff)}
    results={}
    for arm in ARMS:
        if arm=="reference":proofs=ref;elapsed=ref_ns;expanded=0
        else:
            t=perf_counter_ns();proofs,expanded=discover(active,source,TRANSIT,TERMINAL,MAX_HOPS,arm=="typed");elapsed=perf_counter_ns()-t
        ends={e for e,_ in proofs}
        invalid=sum(not proof_valid(p,admitted,source,TRANSIT,TERMINAL,MAX_HOPS) for p in proofs)
        for _,path in sorted(proofs):
            for eid in path:
                i=byid[eid];w=nav.witnesses(tids[i])
                assert w["status"]=="observed" and w["source_text"]==texts[i] and w["observation_id"]==oids[i]
        results[arm]=dict(status_correct=int(status(proofs)==expected),endpoints_exact=int(ends==ref_ends),
            proofs_exact=int(proofs==ref),invalid_proofs=invalid,proofs=len(proofs),
            extra_endpoints=len(ends-ref_ends),missed_endpoints=len(ref_ends-ends),
            unique=int(status(proofs)=="unique"),ambiguous=int(status(proofs)=="ambiguous"),unresolved=int(status(proofs)=="unresolved"),
            expanded=expanded,query_ns=elapsed)
    assert history==tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    return dict(seed=seed,kind=kind,records=len(rows),expected=expected,projection_ns=projection_ns,arms=results)

def main():
    cases=[evaluate(s,k) for s in SEEDS for k in KINDS]
    assert len(cases)==240 and len({(r["seed"],r["kind"]) for r in cases})==240
    def summarize(rs):
        return dict(cases=len(rs),records=sum(r["records"] for r in rs),projection_ns=sum(r["projection_ns"] for r in rs),
            expected={k:sum(r["expected"]==k for r in rs) for k in ("unique","ambiguous","unresolved")},
            arms={a:{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a]} for a in ARMS})
    summary={"all":summarize(cases),**{k:summarize([r for r in cases if r["kind"]==k]) for k in KINDS}}
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,logical_memory_unchanged=True,summary=summary),sort_keys=True))

if __name__=="__main__":main()
