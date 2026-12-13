"""M13.9: exact prefix reuse with per-subject active projection on append streams."""
from collections import defaultdict
from copy import deepcopy
import json
from random import Random
from memoria_resolutiva.evidence_core import EvidenceCore
from .budgeted_route_discovery_gate import Explorer,LIMIT,fixture
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .append_dependency_reuse_gate import observe,validate_batch,batches,dependencies,CAP,CUTOFF,BATCHES

PROTOCOL="mcn-incremental-prefix-reuse-v1"
SEEDS=range(139001,139005)
WIDTHS=(4,12,24)
REGIMES=("irrelevant","sparse","frequent","late")

class SubjectProjection:
    # Only visible facts are retained here: fixed namespace and cutoff.
    # Actual EvidenceCore provides active projection and conflict semantics.
    def __init__(self,rows):
        self.cores={};self.counts=defaultdict(int);self.adj={}
        self.inputs=0;self.appended=0;self.comparisons=0;self.refreshes=0
        self.apply(rows)
    def apply(self,rows):
        affected=set()
        for r in rows:
            if r["namespace"]!="main" or r["epoch"]>CUTOFF:continue
            s=r["subject"]
            if s not in self.cores:self.cores[s]=EvidenceCore()
            observe(self.cores[s],r);self.counts[s]+=1;self.appended+=1;affected.add(s)
        changed=set()
        for s in sorted(affected):
            prev=self.adj.get(s,())
            self.inputs+=self.counts[s];self.refreshes+=1
            current=tuple(sorted(self.cores[s].active_edges(namespace="main",epoch=CUTOFF),key=lambda e:e.evidence_id))
            # Charge actual pair comparisons up to first mismatch; length check
            # separately counted via refreshes.
            equal=len(prev)==len(current)
            if equal:
                for a,b in zip(prev,current):
                    self.comparisons+=1
                    if a!=b:equal=False;break
            if not equal:changed.add(s)
            self.adj[s]=current
        return changed

class PrefixExplorer(Explorer):
    # No global adjacency copy. Record every list consulted, including empty
    # lists, depth/budget-boundary checks, and lists of popped stack frames.
    def __init__(self,adj,source):
        self.adj=adj;self.frames=[(source,(source,),(),0)]
        self.proofs=set();self.inspected=0;self.touched=set();self.reads=0
    def advance(self,budget):
        assert budget>=0
        count=0
        while self.frames:
            node,nodes,ids,i=self.frames[-1]
            self.touched.add(node);self.reads+=1
            es=self.adj.get(node,())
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

def late_batches(seed,rows):
    rng=Random(seed);seq=len(rows)
    target=[r["object"] for r in rows if r["predicate"]=="belongs_to" and r["namespace"]=="main"][-1]
    def token():return "late"+format(rng.getrandbits(64),"016x")
    for step in range(BATCHES):
        batch=[]
        for s,p,o,epoch,ns in ((token(),"mentions",token(),1,"main"),
                              (target,TERMINAL,token(),2+step%2,"main")):
            batch.append((seq,dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"z{seq:06d}")));seq+=1
        yield batch,True

def audit_projection(proj,active):
    expected=defaultdict(list)
    for e in active:expected[e.subject].append(e)
    expected={s:tuple(sorted(v,key=lambda e:e.evidence_id)) for s,v in expected.items()}
    assert {s:v for s,v in proj.adj.items() if v}==expected

def exact(ex,baseline):
    assert ex.packet()==baseline.packet() and ex.frames==baseline.frames

def run_case(seed,width,regime):
    rows,source,cutoff=fixture(seed,"convergent",width);assert cutoff==CUTOFF
    rows=deepcopy(rows);ids={r["id"] for r in rows};core=EvidenceCore()
    for r in rows:observe(core,r)
    proj=SubjectProjection(rows);active=core.active_edges(namespace="main",epoch=CUTOFF)
    audit_projection(proj,active)
    baseline=Explorer(active,source);baseline.advance(CAP)
    whole=Explorer(active,source);whole.advance(CAP);deps,scans=dependencies(whole,source)
    prefix=PrefixExplorer(proj.adj,source);prefix.advance(CAP);exact(prefix,baseline)
    m=dict(cases=1,updates=0,baseline_forward=baseline.inspected,baseline_index=len(active),
           baseline_projection_rows=len(rows),whole_forward=whole.inspected,whole_index=len(active),
           whole_dependency_scans=scans,whole_reuse=0,whole_restart=0,whole_delta_checks=0,
           prefix_forward=prefix.inspected,prefix_reads=prefix.reads,prefix_reuse=0,prefix_restart=0,
           prefix_changed_subject_checks=0,exact_packets=0,exact_proofs=0,partial_packets=0,
           reused_changed_proofs=0,reused_changed_endpoints=0,negative_checks=0,validation_events=0)
    prior_ref=reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
    stream=late_batches(seed,rows) if regime=="late" else batches(seed,regime,rows,source)
    for batch,_ in stream:
        if m["updates"]==0:
            for bad in ([(len(rows)+1,batch[0][1])],[(len(rows),dict(batch[0][1],id=rows[0]["id"]))]):
                try:validate_batch(bad,len(rows),ids)
                except ValueError:m["negative_checks"]+=1
                else:raise AssertionError("invalid feed accepted")
        added=validate_batch(batch,len(rows),ids)
        delta=[r for _,r in batch];m["validation_events"]+=len(delta)
        whole_affected=False
        for r in delta:
            m["whole_delta_checks"]+=1
            if r["namespace"]=="main" and r["epoch"]<=CUTOFF and r["subject"] in deps:whole_affected=True
        changed=proj.apply(delta)
        prefix_affected=False
        for s in sorted(changed):
            m["prefix_changed_subject_checks"]+=1
            if s in prefix.touched:prefix_affected=True
        for r in delta:observe(core,r);rows.append(deepcopy(r))
        ids.update(added)
        active=core.active_edges(namespace="main",epoch=CUTOFF);audit_projection(proj,active)
        baseline=Explorer(active,source);baseline.advance(CAP)
        m["baseline_index"]+=len(active);m["baseline_forward"]+=baseline.inspected
        m["baseline_projection_rows"]+=len(rows)
        if whole_affected:
            whole=Explorer(active,source);whole.advance(CAP);deps,scans=dependencies(whole,source)
            m["whole_forward"]+=whole.inspected;m["whole_index"]+=len(active)
            m["whole_dependency_scans"]+=scans;m["whole_restart"]+=1
        else:m["whole_reuse"]+=1
        if prefix_affected:
            prefix=PrefixExplorer(proj.adj,source);prefix.advance(CAP)
            m["prefix_forward"]+=prefix.inspected;m["prefix_reads"]+=prefix.reads;m["prefix_restart"]+=1
        else:m["prefix_reuse"]+=1
        exact(whole,baseline);exact(prefix,baseline)
        m["exact_packets"]+=1;m["updates"]+=1;m["partial_packets"]+=int(bool(prefix.frames))
        ref=reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
        for ex in (whole,prefix):
            check=deepcopy(ex);check.advance(100000)
            assert check.packet()["complete"] and check.proofs==ref
        m["exact_proofs"]+=1
        if not prefix_affected:
            m["reused_changed_proofs"]+=int(ref!=prior_ref)
            m["reused_changed_endpoints"]+=int({e for e,_ in ref}!={e for e,_ in prior_ref})
        prior_ref=ref
    m.update(prefix_projection_rows=proj.inputs,prefix_visible_appends=proj.appended,
             prefix_edge_comparisons=proj.comparisons,prefix_subject_refreshes=proj.refreshes)
    return m

def main():
    groups=defaultdict(list)
    for seed in SEEDS:
        for width in WIDTHS:
            for regime in REGIMES:groups[regime].append(run_case(seed,width,regime))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()}
    summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==48 and a["updates"]==a["exact_packets"]==a["exact_proofs"]==576
    assert a["negative_checks"]==96 and a["prefix_reuse"]+a["prefix_restart"]==576
    assert a["prefix_reuse"]>a["whole_reuse"] and a["reused_changed_proofs"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
