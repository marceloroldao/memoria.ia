"""M13.4: admissible reverse-distance pruning, with charged preprocessing."""
from collections import defaultdict,deque
from random import Random
from time import perf_counter_ns
import hashlib,json
from memoria_resolutiva.evidence_core import EvidenceCore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .longmemeval_retrieval_gate import VolatileObservations
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .typed_endpoint_discovery_gate import reference_active
from .variable_route_discovery_gate import reference,status,TRANSIT,TERMINAL
from .budgeted_route_discovery_gate import Explorer,audit,LIMIT

PROTOCOL="mcn-admissible-route-pruning-v1"
KINDS=("sparse","productive","early_ambiguity","unreachable","shared_dead","cycle")
WIDTHS=(4,12,24)
SEEDS=range(134001,134009)
BUDGETS=(4,16,64,256,4096)
ARMS=("plain","pruned")

def fixture(seed,kind,width):
    rng=Random(seed*97+KINDS.index(kind)*37+width)
    def token():return "n"+format(rng.getrandbits(64),"016x")
    source,first,second,hub=(token() for _ in range(4))
    rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    for i in range(width):
        b,c,d=token(),token(),token()
        add(source,"connected_to",b)
        if kind=="shared_dead":
            add(b,"located_at",hub);add(hub,"connected_to",d)
            add(d,"mentions",first)
        else:
            add(b,"located_at",c);add(c,"belongs_to",d)
            if kind=="productive" or kind=="sparse" and i==width-1 or kind=="cycle" and i==width-1:
                add(d,TERMINAL,first)
            elif kind=="early_ambiguity" and i<2:
                add(d,TERMINAL,first if i==0 else second)
            if kind=="cycle":add(c,"connected_to",source)
            add(d,"mentions",second)
        add(d,TERMINAL,second,1,"other")
    if kind=="shared_dead":add(source,TERMINAL,first)
    # Nonreachable terminals test that reverse preparation is not free.
    for _ in range(width):
        b,c=token(),token();add(b,TERMINAL,c)
    for i,r in enumerate(rows):r["id"]=f"p{i:05d}"
    return rows,source,3

def reverse_lower_bounds(edges):
    """Shortest distance ignoring visited-node constraints is a lower bound."""
    reverse=defaultdict(list);distance={};scan=0;reverse_steps=0
    for e in edges:
        scan+=1
        if e.predicate==TERMINAL:distance[e.subject]=1
        elif e.predicate in TRANSIT:reverse[e.object].append(e.subject)
    queue=deque(sorted(distance))
    while queue:
        node=queue.popleft()
        if distance[node]>=LIMIT:continue
        for pred in reverse[node]:
            reverse_steps+=1
            if pred not in distance:
                distance[pred]=distance[node]+1;queue.append(pred)
    return distance,scan,reverse_steps

class PrunedExplorer(Explorer):
    def __init__(self,edges,source):
        super().__init__(edges,source)
        self.dist,self.reverse_scan,self.reverse_steps=reverse_lower_bounds(edges)
        self.pruned=0
        if self.dist.get(source,LIMIT+1)>LIMIT:
            self.frames=[];self.pruned+=1
    def advance(self,budget):
        assert budget>=0
        count=0
        while self.frames:
            node,nodes,ids,i=self.frames[-1];es=self.adj[node]
            if len(ids)>=LIMIT or i>=len(es):
                self.frames.pop();continue
            if count>=budget:break
            e=es[i];self.frames[-1]=(node,nodes,ids,i+1)
            self.inspected+=1;count+=1
            if e.object in nodes:continue
            path=ids+(e.evidence_id,)
            if e.predicate==TERMINAL:
                self.proofs.add((e.object,path))
            elif e.predicate in TRANSIT and len(path)<LIMIT:
                if self.dist.get(e.object,LIMIT+1)>LIMIT-len(path):
                    self.pruned+=1;continue
                self.frames.append((e.object,nodes+(e.object,),path,0))
        assert count<=budget
        return self.packet()

def evaluate(seed,kind,width):
    rows,source,cutoff=fixture(seed,kind,width)
    texts=[json.dumps(r,sort_keys=True,separators=(",",":")) for r in rows]
    raw=VolatileObservations();oids=[ingest(raw,t,i) for i,t in enumerate(texts)]
    obs=raw.ordered_from();digest=hashlib.sha256(json.dumps(obs,sort_keys=True).encode()).hexdigest()
    index=StructuralTrajectoryIndex();index.sync_observations(raw);snap=index.snapshot()
    tids={r.sequence:r.trajectory_id for r in snap}
    core=EvidenceCore()
    for i,r in enumerate(rows):
        core.observe_relation(r["subject"],r["predicate"],r["object"],evidence_id=r["id"],source_text=texts[i],namespace=r["namespace"],epoch=r["epoch"])
    history=tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    t=perf_counter_ns();edges=core.active_edges(namespace="main",epoch=cutoff);projection_ns=perf_counter_ns()-t
    ref=reference(rows,source,cutoff,TRANSIT,TERMINAL,LIMIT)
    assert status(ref)==("ambiguous" if kind=="early_ambiguity" else "unresolved" if kind=="unreachable" else "unique")
    admitted={r["id"]:r for r in reference_active(rows,cutoff)}
    results={}
    for arm,cls in (("plain",Explorer),("pruned",PrunedExplorer)):
        t=perf_counter_ns();ex=cls(edges,source);prepare_ns=perf_counter_ns()-t
        checkpoints={};previous=0;query_ns=0
        for b in BUDGETS:
            t=perf_counter_ns();packet=ex.advance(b-previous);query_ns+=perf_counter_ns()-t;previous=b
            assert packet["inspected"]<=b
            a=audit(packet,ref,admitted,source)
            a["early_ambiguity"]=int(not packet["complete"] and packet["outcome"]=="ambiguous")
            checkpoints[str(b)]=a
        assert packet["complete"] and packet["proofs"]==ref
        reverse_scan=getattr(ex,"reverse_scan",0);reverse_steps=getattr(ex,"reverse_steps",0)
        results[arm]=dict(checkpoints=checkpoints,forward=packet["inspected"],adjacency_scan=len(edges),
            reverse_scan=reverse_scan,reverse_steps=reverse_steps,
            counted_work=len(edges)+reverse_scan+reverse_steps+packet["inspected"],
            pruned=getattr(ex,"pruned",0),prepare_ns=prepare_ns,query_ns=query_ns)
    byid={r["id"]:i for i,r in enumerate(rows)}
    proof_ids={eid for _,p in ref for eid in p}
    assert len(proof_ids)<=256
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=obs,max_calls=256,max_rows=64,max_seconds=120)
    for eid in sorted(proof_ids):
        i=byid[eid];w=nav.witnesses(tids[i])
        assert w["status"]=="observed" and w["source_text"]==texts[i] and w["observation_id"]==oids[i]
    assert history==tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    assert snap==index.snapshot() and digest==hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()
    return dict(seed=seed,kind=kind,width=width,records=len(rows),proofs=len(ref),witnesses=len(proof_ids),projection_ns=projection_ns,arms=results)

def main():
    cases=[evaluate(s,k,w) for s in SEEDS for k in KINDS for w in WIDTHS]
    assert len(cases)==144 and len({(r["seed"],r["kind"],r["width"]) for r in cases})==144
    def summarize(rs):
        return dict(cases=len(rs),records=sum(r["records"] for r in rs),proofs=sum(r["proofs"] for r in rs),
            witnesses=sum(r["witnesses"] for r in rs),projection_ns=sum(r["projection_ns"] for r in rs),
            arms={a:{**{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a] if k!="checkpoints"},
                "checkpoints":{str(b):{k:sum(r["arms"][a]["checkpoints"][str(b)][k] for r in rs)
                for k in rs[0]["arms"][a]["checkpoints"][str(b)]} for b in BUDGETS}} for a in ARMS})
    summary={"all":summarize(cases),**{k:summarize([r for r in cases if r["kind"]==k]) for k in KINDS}}
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,logical_memory_unchanged=True,summary=summary),sort_keys=True))

if __name__=="__main__":main()
