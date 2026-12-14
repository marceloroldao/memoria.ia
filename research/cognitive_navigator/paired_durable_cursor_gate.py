"""M14.23: paired durable full replay vs incremental cursor; process exits."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from statistics import median
from random import Random
from math import prod
import json,os,sys,subprocess
from .snapshot_envelope_gate import Snapshot,Receiver,seal,TEST_KEY,MAX_CAP,MAX_PRODUCT
from .durable_session_gate import connect,oracle
from .incremental_durable_cursor_gate import PersistentCursor,initialize,CAPS
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,expand,status
from .generic_domain_propagation_gate import prune
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS

PROTOCOL="mcn-paired-durable-cursor-v1"
SEEDS=(142307,142319)
REPEATS=3
MODES=("full","incremental")

class TimedSnapshot:
    def __init__(self,snapshot,previous,cursors,mode,times):
        self.s=snapshot;self.previous=previous;self.cursors=cursors;self.mode=mode;self.times=times;self.delta=0
    def __getattr__(self,k):return getattr(self.s,k)
    def compute(self,cap,shared):
        if shared or not max(0,self.previous)<=cap<=MAX_CAP:raise ValueError("budget")
        t=perf_counter_ns()
        if self.mode=="full":
            self.cursors=[SharedExplorer(self.adj,s) for s in self.roots]
            budget=cap
        else:budget=cap-max(0,self.previous)
        prior=sum(x.inspected for x in self.cursors)
        packets=[x.advance(budget) for x in self.cursors]
        parts=[p["proofs"] for p in packets]
        complete=all(p["complete"] for p in packets);inspected=[p["inspected"] for p in packets]
        self.delta=sum(inspected)-prior
        self.times["traversal_ns"]+=perf_counter_ns()-t
        t=perf_counter_ns()
        if prod(max(1,len(groups(p))) for p in parts)>MAX_PRODUCT:raise ValueError("local_product")
        filtered,_=prune(parts,self.edges,self.ix);out,_=resolve(filtered,self.edges,self.ix)
        self.times["join_ns"]+=perf_counter_ns()-t
        return out,complete,inspected,parts

class PairedCursor(PersistentCursor):
    def accept_mode(self,packet,mode,crash=None):
        start=perf_counter_ns();times=Counter()
        db=connect(self.path)
        try:
            t=perf_counter_ns();db.execute("BEGIN IMMEDIATE")
            row=self.row(db);cursors=self.restore(row)
            times["restore_ns"]=perf_counter_ns()-t
            proxy=TimedSnapshot(self.snapshot,row[2],cursors,mode,times)
            r=Receiver(proxy,self.session,TEST_KEY);r.last,r.cap=row[1:3]
            t=perf_counter_ns();out,state=r.accept(packet)
            times["envelope_ns"]=perf_counter_ns()-t-times["traversal_ns"]-times["join_ns"]
            t=perf_counter_ns();blob=self.checkpoint(r.last,r.cap,proxy.cursors)
            times["serialize_ns"]=perf_counter_ns()-t
            t=perf_counter_ns()
            db.execute("UPDATE cursors SET seq=?,cap=?,blob=? WHERE session=?",(r.last,r.cap,blob,self.session))
            if crash=="before_commit":os._exit(81)
            db.execute("COMMIT")
            if crash=="after_commit":os._exit(82)
            times["commit_ns"]=perf_counter_ns()-t
        finally:db.close()
        times["total_ns"]=perf_counter_ns()-start
        return out,state,proxy.delta,blob,dict(times)

def child(path,fixture,session,packet,phase):
    rows,roots,edges=json.loads(Path(fixture).read_text())
    r=PairedCursor(path,Snapshot(rows,roots,edges),session)
    r.accept_mode(Path(packet).read_bytes(),"incremental",phase)

def crash_run(path,fixture,session,packetfile,phase):
    p=subprocess.run([sys.executable,"-m","research.cognitive_navigator.paired_durable_cursor_gate",
         "child",str(path),str(fixture),session,str(packetfile),phase],capture_output=True,timeout=30)
    assert p.returncode=={"before_commit":81,"after_commit":82}[phase],(p.returncode,p.stderr.decode())

def reject(r,packet):
    prior=r.read()
    try:r.accept_mode(packet,"incremental")
    except ValueError:pass
    else:raise AssertionError("accepted duplicate")
    assert r.read()==prior

def case(rows,roots,edges,cid,folder):
    s=Snapshot(rows,roots,edges);ref=oracle(rows,roots,edges)
    metrics={m:[Counter() for _ in range(REPEATS)] for m in MODES};rng=Random(142300+cid)
    for rep in range(REPEATS):
        # Same schema, same storage settings, separate databases. Randomized paired order.
        rs={}
        for mode in MODES:
            path=folder/(mode+str(rep)+".db");initialize(path)
            rs[mode]=PairedCursor(path,s,"paired");rs[mode].register()
        for seq,cap in enumerate(CAPS,1):
            packet=seal(s.body(cap,seq,"paired"),TEST_KEY)
            order=list(MODES);rng.shuffle(order);outcomes={}
            for mode in order:
                r=rs[mode]
                out,state,delta,blob,times=r.accept_mode(packet,mode)
                metrics[mode][rep].update(times);metrics[mode][rep]["inspections"]+=delta
                metrics[mode][rep]["bytes"]+=len(blob)
                outcomes[mode]=(out,state,blob)
                assert r.read()[1:3]==(seq,cap)
            assert outcomes["full"]==outcomes["incremental"]
            assert expand(out)<=ref and state in ("incomplete",status({k for k,_ in ref},True))
        assert expand(out)==ref
        assert all(rs[m].read()[1:3]==(len(CAPS),CAPS[-1]) for m in MODES)
    # Separate actual process exits, not included in performance measurements.
    path=folder/"crash.db";initialize(path);r=PairedCursor(path,s,"crash");r.register()
    fixture=folder/"fixture.json";fixture.write_text(json.dumps([rows,roots,edges]))
    pfile=folder/"packet.bin"
    p1=seal(s.body(4,1,"crash"),TEST_KEY);p2=seal(s.body(1024,2,"crash"),TEST_KEY)
    r.accept_mode(p1,"incremental");prior=r.read();pfile.write_bytes(p2)
    crash_run(path,fixture,"crash",pfile,"before_commit")
    r=PairedCursor(path,s,"crash");assert r.read()==prior
    crash_run(path,fixture,"crash",pfile,"after_commit")
    r=PairedCursor(path,s,"crash");assert r.read()[1:3]==(2,1024)
    # Compare recovered checkpoint byte-for-byte with a clean durable full replay.
    control=folder/"control.db";initialize(control);c=PairedCursor(control,s,"crash");c.register()
    c.accept_mode(p1,"full");expected=c.accept_mode(p2,"full")
    assert r.read()==c.read() and expand(expected[0])==ref
    reject(r,p2)
    db=connect(path)
    try:assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
    finally:db.close()
    return metrics

def main():
    if len(sys.argv)>1:
        assert sys.argv[1]=="child";child(*sys.argv[2:]);return
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    strata={k:{m:[Counter() for _ in range(REPEATS)] for m in MODES} for k in ("wide","random")}
    i=0
    with TemporaryDirectory(prefix="mcn1423-") as tmp:
        for seed in SEEDS:
            fixtures=[("wide",wide_fixture(seed,3,8,k)) for k in WIDE_KINDS]+[("random",random_fixture(seed,3,"wide",k)) for k in KINDS]
            for kind,args in fixtures:
                i+=1;folder=Path(tmp)/str(i);folder.mkdir()
                res=case(*args,i,folder)
                for m in MODES:
                    for rep in range(REPEATS):
                        totals[m][rep].update(res[m][rep]);strata[kind][m][rep].update(res[m][rep])
    def summarize(t):
        return {m:{k:median([r[k] for r in t[m]]) for k in t[m][0]} for m in MODES}
    summary={"all":summarize(totals),**{k:summarize(v) for k,v in strata.items()}}
    a=summary["all"]
    # Predeclared gates, with matched durable paths and per-stratum constraints.
    gate=dict(correctness=True,crash_recovery=True,
        inspections=a["incremental"]["inspections"]<=.5*a["full"]["inspections"],
        latency=a["incremental"]["total_ns"]<=.95*a["full"]["total_ns"],
        stratum_latency=all(v["incremental"]["total_ns"]<=1.05*v["full"]["total_ns"] for k,v in summary.items() if k!="all"),
        bytes=a["incremental"]["bytes"]==a["full"]["bytes"])
    assert i==22
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        provider_calls=0,unsafe=0,cases=i,checkpoints=i*len(CAPS),repeats=REPEATS,process_exits=2*i,
        rollback_recovered=i,committed_recovered=i,replay_rejected=i,summary=summary,
        rounds={m:[dict(x) for x in totals[m]] for m in MODES},gate=gate,pass_gate=all(gate.values())),sort_keys=True))
if __name__=="__main__":main()
