"""M14.27: bounded multi-session volatile working memory; deterministic LRU."""
from collections import Counter,OrderedDict
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from statistics import median
from random import Random
from hashlib import sha256
import json,sys
from .one_time_cache_admission_gate import RAMCursor,retained_size
from .incremental_durable_cursor_gate import initialize,CAPS
from .snapshot_envelope_gate import Snapshot,seal,TEST_KEY
from .durable_session_gate import oracle
from .generic_constraint_graph_gate import expand,status
from .local_support_selection_gate import wide_fixture,random_fixture
from .variable_route_discovery_gate import TERMINAL

PROTOCOL="mcn-global-working-memory-v1"
SEEDS=(142703,142719)
SCHEDULES=("burst","interleaved","mixed")
MODES=("control","individual","partition","global")
REPEATS=3
BUDGET=262144
N=6

class Pool:
    def __init__(self,mode,budget=BUDGET):
        self.mode=mode;self.budget=budget;self.entries=OrderedDict();self.used=0;self.peak=0
    def remove(self,key):
        if key in self.entries:
            entry,payload,size=self.entries.pop(key);self.used-=size
            return entry,payload
        return None,0
    def invalidate(self,key):
        return int(self.remove(key)[0] is not None)
    def accept(self,path,s,key,packet):
        t=perf_counter_ns();m=Counter()
        limit=self.budget//N if self.mode=="partition" else self.budget
        r=RAMCursor(path,s,key,limit=limit)
        r._entry,r._payload_size=self.remove(key)
        out,state,blob,stats=r.accept_mode(packet,"control" if self.mode=="control" else "optimized")
        m.update(stats)
        size=m.pop("retained_bytes",0)
        if r._entry is not None:
            assert size>0
            if self.mode=="global":
                while self.entries and self.used+size>self.budget:
                    self.remove(next(iter(self.entries)));m["evictions"]+=1
            self.entries[key]=(r._entry,r._payload_size,size);self.used+=size
        self.peak=max(self.peak,self.used)
        if self.mode in ("partition","global"):assert self.used<=self.budget
        # Per-entry accounting includes head and payload; manager overhead and transient objects excluded.
        m["total_pool_ns"]=perf_counter_ns()-t
        return out,state,blob,m
    def audit(self):
        assert self.used==sum(x[2] for x in self.entries.values())
        assert all(retained_size(x[0])<=x[2] for x in self.entries.values())
        if self.mode in ("partition","global"):assert self.used<=self.budget

def fixtures(seed):
    return [wide_fixture(seed,3,8,"wide_dense"),wide_fixture(seed+1,3,8,"wide_dense"),
            wide_fixture(seed+2,3,8,"wide_sparse"),wide_fixture(seed+3,3,4,"wide_parallel"),
            random_fixture(seed+4,3,"wide","mixed_density"),random_fixture(seed+5,3,"wide","dense_random")]

def schedule(kind):
    if kind=="burst":return [(i,c) for i in range(N) for c in CAPS]
    if kind=="interleaved":return [(i,c) for c in CAPS for i in range(N)]
    # Two hot sessions, then four cold, then return to hot sessions.
    return [(i,c) for c in CAPS[:3] for i in (0,1)]+[(i,c) for i in range(2,N) for c in CAPS]+[(i,c) for c in CAPS[3:] for i in (0,1)]

def case(seed,kind,folder):
    fs=fixtures(seed);ss=[Snapshot(*f) for f in fs];refs=[oracle(*f) for f in fs]
    names=["session-"+str(i) for i in range(N)];rng=Random(seed+SCHEDULES.index(kind))
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    peaks={m:0 for m in MODES};audit=Counter();fair={m:Counter() for m in MODES}
    for rep in range(REPEATS):
        paths={m:folder/(m+str(rep)+".db") for m in MODES};pools={m:Pool(m) for m in MODES}
        for mode in MODES:
            initialize(paths[mode])
            for s,k in zip(ss,names):RAMCursor(paths[mode],s,k).register()
        seq=[0]*N
        for i,cap in schedule(kind):
            seq[i]+=1;s=ss[i];k=names[i]
            packet=seal(s.body(cap,seq[i],k),TEST_KEY)
            order=list(MODES);rng.shuffle(order);outcomes={}
            for mode in order:
                out,state,blob,m=pools[mode].accept(paths[mode],s,k,packet)
                totals[mode][rep].update(m);outcomes[mode]=(out,state,blob)
                if rep==0:fair[mode][k]+=m["hits"]
            assert all(v==outcomes["control"] for v in outcomes.values())
            assert expand(out)<=refs[i] and state in ("incomplete",status({k for k,_ in refs[i]},True))
            if cap==CAPS[-1]:assert expand(out)==refs[i]
            if rep==0:
                for pool in pools.values():pool.audit()
        assert seq==[len(CAPS)]*N
        for mode in MODES:peaks[mode]=max(peaks[mode],pools[mode].peak)
        if rep==0:
            # Change snapshot and retire original session; do not transfer cache to new context.
            i=0;s=ss[i];rows,roots,edges=fs[i]
            old=next(r for r in rows if r["predicate"]==TERMINAL and r["namespace"]=="main")
            amended=rows+[dict(old,id="m1427-update",object="changed-terminal",epoch=2)]
            changed=Snapshot(amended,roots,edges);new="updated"
            pool=pools["global"];pool.invalidate(names[i]);pool.audit()
            try:RAMCursor(paths["global"],changed,names[i]).register()
            except ValueError:audit["snapshot_rejected"]+=1
            else:raise AssertionError("old snapshot rebound")
            RAMCursor(paths["global"],changed,new).register()
            out,_,_,m=pool.accept(paths["global"],changed,new,seal(changed.body(1024,1,new),TEST_KEY))
            assert m["joins"]==1 and m["hits"]==0 and expand(out)==oracle(amended,roots,edges)
            audit["updated_sessions"]+=1;pool.audit()
            # Explicit receiver-pool lifetime reset: no cache survives, durable cursor does.
            cold=Pool("global")
            out,_,_,m=cold.accept(paths["global"],changed,new,seal(changed.body(1024,2,new),TEST_KEY))
            assert m["joins"]==1 and m["hits"]==0 and expand(out)==oracle(amended,roots,edges)
            audit["pool_restart_misses"]+=1
    return totals,peaks,audit,fair

def main():
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    strata={k:{m:[Counter() for _ in range(REPEATS)] for m in MODES} for k in SCHEDULES}
    peaks=Counter();audit=Counter();fair={};i=0
    with TemporaryDirectory(prefix="mcn1427-") as tmp:
        for seed in SEEDS:
            for kind in SCHEDULES:
                i+=1;folder=Path(tmp)/str(i);folder.mkdir()
                ms,ps,a,f=case(seed,kind,folder);audit.update(a)
                fair[str(seed)+":"+kind]={m:dict(v) for m,v in f.items()}
                for m in MODES:
                    peaks[m]=max(peaks[m],ps[m])
                    for rep in range(REPEATS):
                        totals[m][rep].update(ms[m][rep]);strata[kind][m][rep].update(ms[m][rep])
    def summarize(t):
        return {m:{k:median([r[k] for r in t[m]]) for k in sorted(set().union(*(set(r) for r in t[m])))} for m in MODES}
    summary={"all":summarize(totals),**{k:summarize(v) for k,v in strata.items()}}
    a=summary["all"];g=a["global"];c=a["control"];p=a["partition"]
    # Freeze gates before execution; compare equal-budget partition, and no-cache baseline.
    gate=dict(correctness=True,snapshot_and_restart=True,memory=peaks["global"]<=BUDGET and peaks["partition"]<=BUDGET,
              hits=g.get("hits",0)>0,eviction=g.get("evictions",0)>0,
              joins=g["joins"]<=.8*c["joins"],better_than_partition=g["joins"]<=p["joins"],
              latency=g["total_pool_ns"]<=.95*c["total_pool_ns"],
              stratum_latency=all(v["global"]["total_pool_ns"]<=1.05*v["control"]["total_pool_ns"] for k,v in summary.items() if k!="all"),
              durable_bytes=all(v["cursor_bytes"]==c["cursor_bytes"] for v in a.values()))
    assert i==6 and c["joins"]==180 and all(v["joins"]+v.get("hits",0)==180 for v in a.values())
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        provider_calls=0,unsafe=0,workloads=i,sessions=i*N,checkpoints=180,repeats=REPEATS,budget=BUDGET,peaks=dict(peaks),
        audit=dict(audit),per_session_hits=fair,summary=summary,rounds={m:[dict(x) for x in totals[m]] for m in MODES},gate=gate,pass_gate=all(gate.values())),sort_keys=True))
if __name__=="__main__":main()
