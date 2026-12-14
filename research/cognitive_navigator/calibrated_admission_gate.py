"""M14.31: train/freeze/held-out amortization calibration."""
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
from .one_time_cache_admission_gate import RAMCursor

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
            t=perf_counter_ns();filtered,pm=prune(parts,self.edges,self.ix);out,sm=resolve(filtered,self.edges,self.ix)
            self.m["structural_cost"]=sum(pm.values())+sum(sm.values())+len(out)*(len(parts)+len(self.edges))
            self.m["join_ns"]+=perf_counter_ns()-t;self.m["joins"]+=1
        self.result=out
        return out,complete,inspected,parts

class ValueCursor(PersistentCursor):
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
                    if not self.admit(proxy,lower) or lower>self.limit:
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
                    if not self.admit(proxy,size,size) or size>self.limit:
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

# M14.28 workload and policy
from collections import OrderedDict
from .global_working_memory_gate import Pool
from .snapshot_envelope_gate import fingerprint
from .local_support_selection_gate import wide_fixture,random_fixture

PROTOCOL="mcn-calibrated-admission-v1"
SEEDS=(143003,143019)
SCHEDULES=("sparse","alternating","revisit")
MODES=("control","both","t1","t2","t4","t8")
REPEATS=3
BUDGET=262144
RESERVE=4096
ENTRY_BUDGET=BUDGET-RESERVE
N=6

class ValuePool:
    """Deterministic online density policy. No future schedule, clocks or oracle."""
    def __init__(self,entry_limit=ENTRY_BUDGET,mode="value"):
        self.mode=mode;self.memo=True;self.decay=True;self.entry_limit=entry_limit;self.entries=OrderedDict();self.history={};self.used=0;self.peak=0;self.step=0
        self.meta_peak=0
    def remove(self,k):
        if k in self.entries:
            entry,payload,size,value=self.entries.pop(k);self.used-=size
            return entry,payload
        return None,0
    def invalidate(self,k):
        self.remove(k);self.history.pop(k,None)
    def effective(self,k):
        value=self.entries[k][3]
        age=max(0,self.step-self.history[k][4])
        return max(1,value >> min(3,age//6)) if self.decay else value
    def victims(self,size,value):
        if size>ENTRY_BUDGET:return None
        need=self.used+size-ENTRY_BUDGET
        if need<=0:return []
        # Small bounded pool: sort by exact rational density and then recency.
        from fractions import Fraction
        order=sorted(self.entries,key=lambda k:Fraction(self.effective(k),self.entries[k][2]))
        freed=0;lost=0;victims=[]
        for k in order:
            _,_,sz,_=self.entries[k];val=self.effective(k)
            if value*sz<=val*size:return None
            freed+=sz;lost+=val;victims.append(k)
            if freed>=need:return victims if value>lost else None
        return None
    def accept(self,path,s,key,packet):
        start=perf_counter_ns();self.step+=1;m=Counter()
        r=ValueCursor(path,s,key,limit=self.entry_limit);r._entry,r._payload_size=self.remove(key)
        prior=self.history.get(key)
        decision={}
        def admit(proxy,lower,actual=None):
            t=perf_counter_ns()
            if not decision:
                sig=fingerprint([sorted(p) for p in proxy.parts])
                recurrence=min(3,prior[3]+1) if prior and prior[0]==sig else 0
                cost=proxy.m.get("structural_cost",0) or (prior[1] if prior and prior[0]==sig else 1)
                value=max(1,cost)*(1+recurrence)
                # Prior exact size only used as an admission estimate; never as identity proof.
                estimate=max(lower,prior[2]) if prior and prior[0]==sig else lower
                decision.update(sig=sig,cost=cost,value=value,recurrence=recurrence,estimate=estimate,
                    same_refusal=bool(prior and prior[0]==sig and prior[5] and prior[6]))
            if self.mode!="both" and actual is None:
                # Estimated reconstruction savings vs one-time admission and repeat lookup.
                # No clocks, learned coefficients, future schedule or oracle in policy.
                slots=len(proxy.parts)+len(proxy.edges)
                proof_members=sum(map(len,proxy.parts))
                preparation=128+4*len(proxy.result)*slots+2*proof_members
                expected_hits=1+min(2,decision["recurrence"])
                benefit=expected_hits*decision["cost"]
                overhead=preparation+expected_hits*(32+proof_members)
                m["predicted_benefit"]+=benefit;m["predicted_overhead"]+=overhead
                if 4*benefit<=THRESHOLDS[self.mode]*overhead:
                    m["amortization_bypasses"]+=1
                    m["policy_ns"]+=perf_counter_ns()-t
                    return False
                m["amortization_admissions"]+=1
            size=actual if actual is not None else decision["estimate"]
            selected=self.victims(size,decision["value"])
            if actual is not None:
                decision["victims"]=selected;decision["actual"]=actual
            elif self.memo and decision["same_refusal"]:
                if selected is None:m["memo_bypasses"]+=1
                else:m["refusals_reconsidered"]+=1
            m["policy_ns"]+=perf_counter_ns()-t
            return selected is not None
        r.admit=admit
        out,state,blob,stats=r.accept_mode(packet,"optimized");m.update(stats)
        size=m.pop("retained_bytes",0)
        # Policy metadata remains bounded even when a candidate is bypassed.
        assert decision
        known_actual=bool(size or "actual" in decision or (self.memo and decision["same_refusal"]))
        remembered=size or (decision.get("actual",decision["estimate"]) if self.memo else decision["estimate"])
        self.history[key]=(decision["sig"],decision["cost"],remembered,decision["recurrence"],self.step,
                           r._entry is None,known_actual)
        if r._entry is not None:
            assert size>0 and decision["victims"] is not None
            for k in decision["victims"]:self.remove(k);m["evictions"]+=1
            self.entries[key]=(r._entry,r._payload_size,size,decision["value"]);self.used+=size
        assert len(self.history)<=N and self.used<=ENTRY_BUDGET
        self.peak=max(self.peak,self.used)
        m["total_pool_ns"]=perf_counter_ns()-start
        return out,state,blob,m
    def audit(self):
        meta=retained_size(self.history)
        self.meta_peak=max(self.meta_peak,meta)
        assert len(self.history)<=N and meta<=RESERVE
        assert self.used==sum(x[2] for x in self.entries.values())
        assert all(retained_size(x[0])<=x[2] for x in self.entries.values())
        assert self.used+meta<=BUDGET

from . import refusal_decay_factorial_gate as old29
from . import amortized_working_memory_gate as old30
THRESHOLDS={"t1":1,"t2":2,"t4":4,"t8":8}
TRAIN=((142903,"rotating"),(142919,"phase_shift"),(143003,"sparse"),(143019,"revisit"))
TEST_SEEDS=(143103,143119)
TEST_KINDS=("pressure","low_reuse","bursty")
PHASE="train"

def fixtures(seed):
    if seed in (142903,142919):return old29.fixtures(seed)
    if seed in (143003,143019):return old30.fixtures(seed)
    return [wide_fixture(seed,3,8,"wide_dense"),wide_fixture(seed+1,3,8,"wide_dense"),
            wide_fixture(seed+2,3,8,"wide_parallel"),wide_fixture(seed+3,3,8,"wide_asymmetric"),
            random_fixture(seed+4,3,"wide","mixed_density"),random_fixture(seed+5,3,"narrow","frustrated_cycle")]

def schedule(kind):
    if kind in old29.SCHEDULES:return old29.schedule(kind)
    if kind in old30.SCHEDULES:return old30.schedule(kind)
    if kind=="pressure":
        return [(i,c) for c in CAPS for i in range(N)]+[(i,1024) for i in (5,3,1,4,2,0)]
    if kind=="low_reuse":
        return [(i,4) for i in range(N)]+[(i,1024) for i in (3,0,5,1,4,2)]
    return [(i,4) for i in range(N)]+[(i,c) for pair in ((2,5),(1,4),(0,3)) for c in (16,64,1024,1024) for i in pair]

def workload(seed,kind,folder):
    fs=fixtures(seed);ss=[Snapshot(*f) for f in fs];refs=[oracle(*f) for f in fs]
    names=["session-"+str(i) for i in range(N)];rng=Random(seed+sum(map(ord,kind)))
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    peaks=Counter();fair={m:Counter() for m in MODES};audit=Counter();meta_peak=0;eligible=Counter();previous={}
    steps=schedule(kind)
    for rep in range(REPEATS):
        paths={m:folder/(m+str(rep)+".db") for m in MODES}
        pools={m:(ValuePool(mode=m) if m=="both" or m in THRESHOLDS else Pool(m,ENTRY_BUDGET)) for m in MODES}
        for mode in MODES:
            initialize(paths[mode])
            for s,k in zip(ss,names):RAMCursor(paths[mode],s,k).register()
        seq=[0]*N
        for i,cap in steps:
            seq[i]+=1;s=ss[i];k=names[i];packet=seal(s.body(cap,seq[i],k),TEST_KEY)
            if rep==0:
                proof_state=tuple(s.compute(cap,False)[3])
                if k in previous and proof_state==previous[k]:eligible[k]+=1
                previous[k]=proof_state
            order=list(MODES);rng.shuffle(order);outcomes={}
            for mode in order:
                out,state,blob,m=pools[mode].accept(paths[mode],s,k,packet)
                totals[mode][rep].update(m);outcomes[mode]=(out,state,blob)
                if rep==0:fair[mode][k]+=m["hits"]
            assert all(v==outcomes["control"] for v in outcomes.values())
            assert expand(out)<=refs[i] and state in ("incomplete",status({k for k,_ in refs[i]},True))
            if cap==CAPS[-1]:assert expand(out)==refs[i]
            # Audit outside timing; every round, every retained entry and metadata budget.
            for pool in pools.values():pool.audit()
        for mode in MODES:peaks[mode]=max(peaks[mode],pools[mode].peak)
        meta_peak=max(meta_peak,*(pools[m].meta_peak for m in MODES if m=="both" or m in THRESHOLDS))
        if rep==0 and PHASE=="test":
            i=0;rows,roots,edges=fs[i];old=next(x for x in rows if x["predicate"]==TERMINAL and x["namespace"]=="main")
            amended=rows+[dict(old,id="m1428-update",object="changed-terminal",epoch=2)]
            changed=Snapshot(amended,roots,edges);pool=pools["selected"];pool.invalidate(names[i]);pool.audit()
            try:RAMCursor(paths["selected"],changed,names[i]).register()
            except ValueError:audit["snapshot_rejected"]+=1
            else:raise AssertionError("snapshot rebound")
            RAMCursor(paths["selected"],changed,"updated").register()
            out,_,_,m=pool.accept(paths["selected"],changed,"updated",seal(changed.body(1024,1,"updated"),TEST_KEY))
            assert m["joins"]==1 and m["hits"]==0 and expand(out)==oracle(amended,roots,edges)
            audit["updated_sessions"]+=1;pool.audit()
            cold=ValuePool(mode="selected");out,_,_,m=cold.accept(paths["selected"],changed,"updated",seal(changed.body(1024,2,"updated"),TEST_KEY))
            assert m["joins"]==1 and m["hits"]==0 and expand(out)==oracle(amended,roots,edges)
            audit["pool_restart_misses"]+=1;cold.audit()
            tiny=ValuePool(entry_limit=1,mode="selected")
            out,_,_,m=tiny.accept(paths["selected"],changed,"updated",seal(changed.body(1024,3,"updated"),TEST_KEY))
            assert m["joins"]==1 and m["preadmission_rejections"]==1 and not tiny.entries
            assert expand(out)==oracle(amended,roots,edges);tiny.audit()
            audit["oversize_fallback"]+=1
    return totals,peaks,fair,audit,meta_peak,len(steps),eligible


def run_phase(workloads):
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    strata={k:{m:[Counter() for _ in range(REPEATS)] for m in MODES} for _,k in workloads}
    peaks=Counter();audit=Counter();fair={};eligible_all={};meta=0;checkpoints=0
    with TemporaryDirectory(prefix="mcn1431-") as tmp:
        for i,(seed,kind) in enumerate(workloads):
            folder=Path(tmp)/str(i);folder.mkdir()
            ms,ps,f,a,mp,count,eligible=workload(seed,kind,folder)
            audit.update(a);meta=max(meta,mp);checkpoints+=count
            key=str(seed)+":"+kind
            fair[key]={m:dict(v) for m,v in f.items()};eligible_all[key]=dict(eligible)
            for m in MODES:
                peaks[m]=max(peaks[m],ps[m])
                for rep in range(REPEATS):
                    totals[m][rep].update(ms[m][rep]);strata[kind][m][rep].update(ms[m][rep])
    def summarize(t):
        return {m:{k:median([r[k] for r in t[m]]) for k in sorted(set().union(*(set(r) for r in t[m])))} for m in MODES}
    summary={"all":summarize(totals),**{k:summarize(v) for k,v in strata.items()}}
    eligible_sessions=sum(len(v) for v in eligible_all.values())
    eligible_zero={m:sum(fair[k][m].get(s,0)==0 for k,v in eligible_all.items() for s in v) for m in MODES}
    assert all(v["joins"]+v.get("hits",0)==checkpoints for v in summary["all"].values())
    return dict(workloads=workloads,checkpoints=checkpoints,sessions=len(workloads)*N,repeats=REPEATS,
        peaks=dict(peaks),metadata_peak=meta,audit=dict(audit),eligible_sessions=eligible_sessions,
        eligible_zero_hits=eligible_zero,eligible_repeats=eligible_all,per_session_hits=fair,
        summary=summary,rounds={m:[dict(x) for x in totals[m]] for m in MODES})

def main():
    global MODES,PHASE
    source=sha256(Path(__file__).read_bytes()).hexdigest()
    if len(sys.argv)!=3:raise SystemExit("train|test frozen-policy.json")
    phase=sys.argv[1];policy=Path(sys.argv[2])
    if phase=="train":
        PHASE="train";r=run_phase(TRAIN)
        a=r["summary"]["all"]
        best=min(("t1","t2","t4","t8"),key=lambda k:(a[k]["total_pool_ns"],THRESHOLDS[k]))
        chosen=dict(v=1,source_sha256=source,threshold_quarters=THRESHOLDS[best],selected=best,
            calibration_seeds=[x[0] for x in TRAIN],criterion="min median aggregate pool ns; tie lower threshold")
        policy.write_text(json.dumps(chosen,sort_keys=True)+"\n")
        r.update(protocol=PROTOCOL,phase=phase,source_sha256=source,policy=chosen,unsafe=0,provider_calls=0)
    elif phase=="test":
        PHASE="test";chosen=json.loads(policy.read_text())
        assert chosen["source_sha256"]==source and chosen["threshold_quarters"] in (1,2,4,8)
        assert not set(chosen["calibration_seeds"])&set(TEST_SEEDS)
        THRESHOLDS["selected"]=chosen["threshold_quarters"]
        MODES=("control","global","both","selected")
        r=run_phase(tuple((s,k) for s in TEST_SEEDS for k in TEST_KINDS))
        a=r["summary"]["all"];z=a["selected"];c=a["control"]
        gate=dict(correctness=True,restart=True,memory=all(r["peaks"][m]+r["metadata_peak"]<=BUDGET for m in ("both","selected")),
            bypass=z.get("amortization_bypasses",0)>0,
            fewer_materializations=z.get("size_measured",0)<a["both"]["size_measured"],
            eligible_fairness=r["eligible_zero_hits"]["selected"]<=r["eligible_zero_hits"]["both"],
            latency=z["total_pool_ns"]<=.95*c["total_pool_ns"],
            improvement_over_both=z["total_pool_ns"]<=.95*a["both"]["total_pool_ns"],
            stratum_latency=all(v["selected"]["total_pool_ns"]<=1.05*v["control"]["total_pool_ns"] for k,v in r["summary"].items() if k!="all"),
            pressure_eviction=a["both"].get("evictions",0)>0 or a["global"].get("evictions",0)>0,
            durable_bytes=all(v["cursor_bytes"]==c["cursor_bytes"] for v in a.values()))
        r.update(protocol=PROTOCOL,phase=phase,source_sha256=source,policy=chosen,
            policy_sha256=sha256(policy.read_bytes()).hexdigest(),gate=gate,pass_gate=all(gate.values()),unsafe=0,provider_calls=0)
    else:raise SystemExit("invalid phase")
    print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
