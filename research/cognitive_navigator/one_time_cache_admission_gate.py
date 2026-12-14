"""M14.26: one-time admission accounting and content-interned immutable factors."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from statistics import median
from random import Random
from math import prod
from hashlib import sha256
from types import MappingProxyType
import json,sys
from .snapshot_envelope_gate import Snapshot,Receiver,seal,TEST_KEY,MAX_CAP,MAX_PRODUCT
from .durable_session_gate import connect,context,oracle
from .incremental_durable_cursor_gate import PersistentCursor,initialize,CAPS
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,expand,status
from .generic_domain_propagation_gate import prune
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS
from .variable_route_discovery_gate import TERMINAL

PROTOCOL="mcn-one-time-cache-admission-v1"
SEEDS=(142603,142619)
REPEATS=3
MODES=("control","ram","optimized")
MAX_CACHE_BYTES=262144

def retained_size(obj):
    # Conservative Python object-size accounting within the retained graph.
    # Not allocator RSS; count shared object identity once, include dict backing.
    seen=set()
    def walk(x):
        if id(x) in seen:return 0
        seen.add(id(x));n=sys.getsizeof(x)
        if isinstance(x,dict):return n+sum(walk(k)+walk(v) for k,v in x.items())
        if isinstance(x,(tuple,list,set,frozenset)):return n+sum(walk(v) for v in x)
        return n
    return walk(obj)

class VolatileSnapshot:
    def __init__(self,s,previous,cursors,entry,m):
        self.s=s;self.previous=previous;self.cursors=cursors;self.entry=entry;self.m=m
        self.parts=None;self.result=None
    def __getattr__(self,k):return getattr(self.s,k)
    def compute(self,cap,shared):
        if shared or not max(0,self.previous)<=cap<=MAX_CAP:raise ValueError("budget")
        t=perf_counter_ns();prior=sum(x.inspected for x in self.cursors)
        packets=[x.advance(cap-max(0,self.previous)) for x in self.cursors]
        parts=tuple(p["proofs"] for p in packets);self.parts=parts
        complete=all(p["complete"] for p in packets);inspected=[p["inspected"] for p in packets]
        self.m["inspections"]+=sum(inspected)-prior
        self.m["traversal_ns"]+=perf_counter_ns()-t
        if prod(max(1,len(groups(p))) for p in parts)>MAX_PRODUCT:raise ValueError("local_product")
        if self.entry is not None and parts==self.entry[0]:
            out=self.entry[1];self.m["hits"]+=1
        else:
            t=perf_counter_ns();filtered,_=prune(parts,self.edges,self.ix);out,_=resolve(filtered,self.edges,self.ix)
            self.m["join_ns"]+=perf_counter_ns()-t;self.m["joins"]+=1
        self.result=out
        return out,complete,inspected,parts

class RAMCursor(PersistentCursor):
    def __init__(self,path,snapshot,session,limit=MAX_CACHE_BYTES):
        super().__init__(path,snapshot,session);self.limit=limit;self._entry=None;self._payload_size=0
    def accept_mode(self,packet,mode):
        start=perf_counter_ns();m=Counter();db=connect(self.path)
        try:
            t=perf_counter_ns();db.execute("BEGIN IMMEDIATE");row=self.row(db);cursors=self.restore(row)
            head=(row[0],row[1],row[2],sha256(row[3]).digest())
            entry=None
            if mode!="control" and self._entry is not None:
                if self._entry[0]==head and self._entry[1]==tuple(frozenset(x.proofs) for x in cursors):
                    entry=(self._entry[1],self._entry[2])
                else:m["head_invalidations"]+=1
            m["restore_ns"]+=perf_counter_ns()-t
            proxy=VolatileSnapshot(self.snapshot,row[2],cursors,entry,m)
            r=Receiver(proxy,self.session,TEST_KEY);r.last,r.cap=row[1:3]
            t=perf_counter_ns();out,state=r.accept(packet);m["envelope_and_resolution_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();blob=self.checkpoint(r.last,r.cap,cursors);m["serialize_ns"]+=perf_counter_ns()-t
            candidate=None;payload_size=0
            if mode=="optimized":
                t=perf_counter_ns();newhead=(row[0],r.last,r.cap,sha256(blob).digest())
                head_size=retained_size(newhead)
                if entry is not None and proxy.result is entry[1]:
                    candidate=(newhead,entry[0],entry[1]);payload_size=self._payload_size
                    m["size_reused"]+=1
                else:
                    # A lower bound: retained dictionary and one distinct factor tuple per binding.
                    # Empty results are admissible; no speculative large factor copies below this test.
                    n=len(proxy.result);slots=len(self.snapshot.roots)+len(self.snapshot.edges)
                    lower=sys.getsizeof(proxy.result)+n*sys.getsizeof(tuple([None]*slots))
                    if lower>self.limit:
                        m["preadmission_rejections"]+=1
                    else:
                        # Content interning preserves exact factor equality; no caller aliases.
                        intern={}
                        def freeze(f):
                            v=frozenset(f)
                            return intern.setdefault(v,v)
                        frozen={k:tuple(freeze(f) for f in fs) for k,fs in proxy.result.items()}
                        candidate=(newhead,proxy.parts,frozen)
                        payload_size=retained_size((proxy.parts,frozen))
                        m["size_measured"]+=1
                # Count both independent subgraphs and tuple headers conservatively.
                # Payload size is reused only when payload object identities are unchanged.
                if candidate is not None:
                    size=payload_size+head_size+sys.getsizeof(candidate)
                    if size>self.limit:
                        candidate=None;payload_size=0;m["capacity_rejections"]+=1
                    else:m["retained_bytes"]=size
                else:m["capacity_rejections"]+=1
                m["cache_prepare_ns"]+=perf_counter_ns()-t
            elif mode=="ram":
                t=perf_counter_ns();newhead=(row[0],r.last,r.cap,sha256(blob).digest())
                if entry is not None and proxy.result is entry[1]:
                    candidate=(newhead,entry[0],entry[1])
                    # Head size constant apart from integers; recompute accounting below.
                else:
                    # Copy factors only once per live identity, never share with caller.
                    intern={}
                    def freeze(f):
                        if id(f) not in intern:intern[id(f)]=frozenset(f)
                        return intern[id(f)]
                    frozen={k:tuple(freeze(f) for f in fs) for k,fs in proxy.result.items()}
                    candidate=(newhead,proxy.parts,frozen)
                size=retained_size(candidate)
                if size>self.limit:
                    candidate=None;m["capacity_rejections"]+=1
                else:m["retained_bytes"]=size
                m["cache_prepare_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns()
            db.execute("UPDATE cursors SET seq=?,cap=?,blob=? WHERE session=?",(r.last,r.cap,blob,self.session))
            db.execute("COMMIT");m["commit_ns"]+=perf_counter_ns()-t
            # Publish cache only after durable commit. Receiver returns decoded packet,
            # not the cached result; local retained containers are private.
            self._entry=candidate;self._payload_size=payload_size
            m["cursor_bytes"]+=len(blob)
        finally:db.close()
        m["total_ns"]+=perf_counter_ns()-start
        return out,state,blob,m

def case(rows,roots,edges,cid,folder):
    s=Snapshot(rows,roots,edges);ref=oracle(rows,roots,edges)
    ms={mode:[Counter() for _ in range(REPEATS)] for mode in MODES};rng=Random(142500+cid)
    audit=Counter();peak=0;opt_peak=0
    for rep in range(REPEATS):
        rs={}
        for mode in MODES:
            p=folder/(mode+str(rep)+".db");initialize(p);rs[mode]=RAMCursor(p,s,"paired");rs[mode].register()
        for seq,cap in enumerate(CAPS,1):
            b=s.body(cap,seq,"paired");packet=seal(b,TEST_KEY);order=list(MODES);rng.shuffle(order);results={}
            for mode in order:
                out,state,blob,m=rs[mode].accept_mode(packet,mode)
                size=m.pop("retained_bytes",0)
                if mode=="optimized":opt_peak=max(opt_peak,size)
                elif mode=="ram":peak=max(peak,size)
                ms[mode][rep].update(m);results[mode]=(out,state,blob)
            assert results["ram"]==results["optimized"]==results["control"]
            assert expand(out)<=ref and state in ("incomplete",status({k for k,_ in ref},True))
            if rep==0:
                r=rs["optimized"];before=r.read();entry=r._entry
                if entry is not None:
                    assert retained_size(entry)<=r._payload_size+retained_size(entry[0])+sys.getsizeof(entry)<=r.limit
                bad=seal({**b,"seq":seq+1,"complete":not b["complete"]},TEST_KEY)
                try:r.accept_mode(bad,"optimized")
                except ValueError:pass
                else:raise AssertionError("false completion")
                assert r.read()==before and r._entry is entry
                audit["false_completion_rejected"]+=1
                # Returned map mutation cannot affect the private cached map.
                result=results["optimized"][0];result.clear()
                if entry is not None:assert entry[2]==results["control"][0]
                audit["mutation_isolated"]+=1
        assert expand(rs["control"].accept_mode(seal(s.body(1024,len(CAPS)+1,"paired"),TEST_KEY),"control")[0])==ref
        # This extra check is outside the measured rounds.
        r=rs["optimized"];seq=len(CAPS)+1
        packet=seal(s.body(1024,seq,"paired"),TEST_KEY)
        if rep==0:
            restarted=RAMCursor(r.path,s,"paired")
            out,state,blob,m=restarted.accept_mode(packet,"optimized")
            assert m["joins"]==1 and m["hits"]==0 and expand(out)==ref
            audit["restart_misses"]+=1
            # Old live object's head is now stale after another writer commits.
            out,state,blob,m=r.accept_mode(seal(s.body(1024,seq+1,"paired"),TEST_KEY),"optimized")
            assert m["joins"]==1 and m["hits"]==0 and expand(out)==ref
            if entry is not None:assert m["head_invalidations"]==1
            audit["external_head_checked"]+=1
            tiny=RAMCursor(r.path,s,"paired",limit=1)
            out,state,blob,m=tiny.accept_mode(seal(s.body(1024,seq+2,"paired"),TEST_KEY),"optimized")
            assert m["capacity_rejections"]==1 and tiny._entry is None and expand(out)==ref
            audit["capacity_fallback"]+=1
    old=next(x for x in rows if x["predicate"]==TERMINAL and x["namespace"]=="main")
    amended=rows+[dict(old,id="m1425-update-"+str(cid),object="new-terminal-"+str(cid),epoch=2)]
    changed=Snapshot(amended,roots,edges)
    r=RAMCursor(rs["optimized"].path,changed,"paired")
    try:r.register()
    except ValueError:audit["snapshot_rejected"]+=1
    else:raise AssertionError("old session rebound")
    fresh=RAMCursor(r.path,changed,"updated");fresh.register()
    out,_,_,m=fresh.accept_mode(seal(changed.body(1024,1,"updated"),TEST_KEY),"optimized")
    assert m["joins"]==1 and m["hits"]==0 and expand(out)==oracle(amended,roots,edges)
    audit["updated_sessions"]+=1
    return ms,audit,peak,opt_peak

def main():
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    strata={k:{m:[Counter() for _ in range(REPEATS)] for m in MODES} for k in ("wide","random")}
    audit=Counter();i=0;peak=0;opt_peak=0
    with TemporaryDirectory(prefix="mcn1425-") as tmp:
        for seed in SEEDS:
            fixtures=[("wide",wide_fixture(seed,3,8,k)) for k in WIDE_KINDS]+[("random",random_fixture(seed,3,"wide",k)) for k in KINDS]
            for kind,args in fixtures:
                i+=1;folder=Path(tmp)/str(i);folder.mkdir()
                ms,a,p,q=case(*args,i,folder);audit.update(a);peak=max(peak,p);opt_peak=max(opt_peak,q)
                for mode in MODES:
                    for rep in range(REPEATS):
                        totals[mode][rep].update(ms[mode][rep]);strata[kind][mode][rep].update(ms[mode][rep])
    def summarize(t):
        return {m:{k:median([r[k] for r in t[m]]) for k in sorted(set().union(*(set(r) for r in t[m])))} for m in MODES}
    summary={"all":summarize(totals),**{k:summarize(v) for k,v in strata.items()}}
    a=summary["all"]
    # Frozen criteria, equal durable paths; no promotion by reduced joins alone.
    z=a["optimized"]
    gate=dict(correctness=True,restart_and_invalidation=True,
        hits=z["hits"]>0,joins=z["joins"]<=.7*a["control"]["joins"],
        latency=z["total_ns"]<=.95*a["control"]["total_ns"],
        improvement_over_ram=z["total_ns"]<=.95*a["ram"]["total_ns"],
        stratum_latency=all(v["optimized"]["total_ns"]<=1.05*v["control"]["total_ns"] for k,v in summary.items() if k!="all"),
        memory=opt_peak<=MAX_CACHE_BYTES,cursor_bytes=z["cursor_bytes"]==a["control"]["cursor_bytes"]==a["ram"]["cursor_bytes"],
        one_time_accounting=z["size_reused"]==z["hits"])
    assert i==22 and z["hits"]+z["joins"]==110
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        provider_calls=0,unsafe=0,cases=i,checkpoints=i*len(CAPS),repeats=REPEATS,limit_bytes=MAX_CACHE_BYTES,peak_retained_bytes=peak,optimized_peak_retained_bytes=opt_peak,summary=summary,
        audit=dict(audit),rounds={m:[dict(x) for x in totals[m]] for m in MODES},gate=gate,pass_gate=all(gate.values())),sort_keys=True))
if __name__=="__main__":main()
