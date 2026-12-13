"""M13.3: resumable deterministic exploration with certified partial outcomes."""
from collections import defaultdict
from random import Random
from time import perf_counter_ns
import hashlib,json
from memoria_resolutiva.evidence_core import EvidenceCore
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .longmemeval_retrieval_gate import VolatileObservations
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .typed_endpoint_discovery_gate import reference_active
from .variable_route_discovery_gate import reference,proof_valid,status,TRANSIT,TERMINAL

PROTOCOL="mcn-budgeted-route-discovery-v1"
KINDS=("late_unique","late_ambiguity","convergent","no_solution","conflict","cycle")
WIDTHS=(4,12,24)
SEEDS=range(133001,133009)
BUDGETS=(4,16,64,256,1024)
LIMIT=4

def fixture(seed,kind,width):
    rng=Random(seed*97+KINDS.index(kind)*37+width)
    def token():return "n"+format(rng.getrandbits(64),"016x")
    source=token();first=token();second=token();rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    for i in range(width):
        b,c,d=token(),token(),token()
        add(source,"connected_to",b);add(b,"located_at",c);add(c,"belongs_to",d)
        if kind=="late_unique" and i==width-1:add(d,TERMINAL,first)
        elif kind=="late_ambiguity" and i in (0,width-1):add(d,TERMINAL,first if i==0 else second)
        elif kind=="convergent":add(d,TERMINAL,first)
        elif kind=="conflict":add(d,TERMINAL,first,2);add(d,TERMINAL,second,2)
        elif kind=="cycle":add(c,"connected_to",source)
        add(d,TERMINAL,second,1,"other")
        add(d,"mentions",first)
    # Preserve deliberate branch order; shuffle is a separate metamorphic test.
    for i,r in enumerate(rows):r["id"]=f"p{i:05d}"
    return rows,source,3

class Explorer:
    """A cursor counts every examined outgoing edge, including rejections.
    No completion claim until frontier exhaustion. A depth bound is part of
    the goal, whereas an operation budget is an interruption of the search.
    """
    def __init__(self,edges,source):
        self.adj=defaultdict(list)
        for e in edges:self.adj[e.subject].append(e)
        for es in self.adj.values():es.sort(key=lambda e:e.evidence_id)
        self.frames=[(source,(source,),(),0)]
        self.proofs=set();self.inspected=0
    def advance(self,budget):
        assert budget>=0
        count=0
        while self.frames:
            node,nodes,ids,i=self.frames[-1]
            es=self.adj[node]
            if len(ids)>=LIMIT or i>=len(es):
                self.frames.pop();continue
            if count>=budget:break
            e=es[i];self.frames[-1]=(node,nodes,ids,i+1)
            self.inspected+=1;count+=1
            if e.object in nodes:continue
            path=ids+(e.evidence_id,)
            if e.predicate==TERMINAL:self.proofs.add((e.object,path))
            elif e.predicate in TRANSIT and len(path)<LIMIT:
                self.frames.append((e.object,nodes+(e.object,),path,0))
        assert count<=budget
        return self.packet()
    def packet(self):
        complete=not self.frames
        ends={e for e,_ in self.proofs}
        # Ambiguity is monotonic once two distinct valid endpoints are seen.
        # The result set itself remains incomplete until exhaustion.
        outcome="ambiguous" if len(ends)>=2 else status(self.proofs) if complete else "incomplete"
        return dict(complete=complete,outcome=outcome,proofs=frozenset(self.proofs),inspected=self.inspected)

def audit(packet,ref,admitted,source):
    proofs=packet["proofs"]
    assert proofs<=ref
    assert all(proof_valid(p,admitted,source,TRANSIT,TERMINAL,LIMIT) for p in proofs)
    if packet["complete"]:assert proofs==ref and packet["outcome"]==status(ref)
    elif packet["outcome"]=="ambiguous":assert status(ref)=="ambiguous" and len({e for e,_ in proofs})>=2
    else:assert packet["outcome"]=="incomplete"
    return dict(complete=int(packet["complete"]),certified=int(packet["outcome"]!="incomplete"),
        incomplete=int(packet["outcome"]=="incomplete"),ambiguous=int(packet["outcome"]=="ambiguous"),
        unsafe=int(packet["outcome"] not in ("incomplete",status(ref))),
        naive_unsafe=int(status(proofs)!=status(ref)),inspected=packet["inspected"],proofs=len(proofs))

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
    assert status(ref)==("unique" if kind in ("late_unique","convergent") else "ambiguous" if kind=="late_ambiguity" else "unresolved")
    admitted={r["id"]:r for r in reference_active(rows,cutoff)}
    t=perf_counter_ns();resume=Explorer(edges,source);adj_ns=perf_counter_ns()-t
    checkpoints={};previous=0;restart_total=0;resume_total=0
    for b in BUDGETS:
        t=perf_counter_ns();packet=resume.advance(b-previous);resume_total+=perf_counter_ns()-t
        previous=b
        t=perf_counter_ns();fresh=Explorer(edges,source).advance(b);restart_total+=perf_counter_ns()-t
        assert fresh==packet and packet["inspected"]<=b
        checkpoints[str(b)]=audit(packet,ref,admitted,source)
        checkpoints[str(b)]["restart_cumulative_inspected"]=sum(checkpoints[str(x)]["inspected"] for x in BUDGETS if x<=b)
    assert packet["complete"]
    shuffled=list(edges);Random(seed).shuffle(shuffled)
    # Determinism under insertion-order changes after identical active projection.
    assert Explorer(shuffled,source).advance(BUDGETS[-1])==packet
    byid={r["id"]:i for i,r in enumerate(rows)}
    # Witness validation once per distinct premise in the final proof set;
    # checkpoint proofs were verified subsets of that same set.
    proof_ids={eid for _,p in packet["proofs"] for eid in p}
    assert len(proof_ids)<=256  # max 24 branches * 4 edges = 96 distinct witnesses
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=obs,max_calls=256,max_rows=64,max_seconds=120)
    for eid in sorted(proof_ids):
        i=byid[eid];w=nav.witnesses(tids[i])
        assert w["status"]=="observed" and w["source_text"]==texts[i] and w["observation_id"]==oids[i]
    assert history==tuple(core.evidence_history(namespace="main"))+tuple(core.evidence_history(namespace="other"))
    assert snap==index.snapshot() and digest==hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()
    return dict(seed=seed,kind=kind,width=width,records=len(rows),witnesses=len(proof_ids),
        projection_ns=projection_ns,adj_ns=adj_ns,resume_ns=resume_total,restart_ns=restart_total,checkpoints=checkpoints)

def main():
    cases=[evaluate(s,k,w) for s in SEEDS for k in KINDS for w in WIDTHS]
    assert len(cases)==144 and len({(r["seed"],r["kind"],r["width"]) for r in cases})==144
    def summarize(rs):
        return dict(cases=len(rs),records=sum(r["records"] for r in rs),witnesses=sum(r["witnesses"] for r in rs),
            timing={k:sum(r[k] for r in rs) for k in ("projection_ns","adj_ns","resume_ns","restart_ns")},
            checkpoints={str(b):{k:sum(r["checkpoints"][str(b)][k] for r in rs) for k in rs[0]["checkpoints"][str(b)]} for b in BUDGETS})
    summary={"all":summarize(cases),**{k:summarize([r for r in cases if r["kind"]==k]) for k in KINDS},
             "by_width":{str(w):summarize([r for r in cases if r["width"]==w]) for w in WIDTHS}}
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,logical_memory_unchanged=True,summary=summary),sort_keys=True))

if __name__=="__main__":main()
