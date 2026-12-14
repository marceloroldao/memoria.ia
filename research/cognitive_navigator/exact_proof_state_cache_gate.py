"""M14.24: authenticated exact proof-state result reuse, paired durable control."""
from collections import Counter
from hashlib import sha256
from hmac import digest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from statistics import median
from random import Random
from math import prod
import json
from .snapshot_envelope_gate import Snapshot,Receiver,seal,open_body,TEST_KEY,MAX_CAP,MAX_PRODUCT,bounded_table,fingerprint
from .durable_session_gate import connect,oracle,context
from .incremental_durable_cursor_gate import PersistentCursor,initialize,CAPS
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,expand,status
from .generic_domain_propagation_gate import prune
from .wire_consumer_parity_gate import encode_table
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS
from .variable_route_discovery_gate import TERMINAL

PROTOCOL="mcn-exact-proof-state-cache-v1"
SEEDS=(142403,142419)
REPEATS=3
MODES=("control","cache")
CACHE_KEY=digest(TEST_KEY,b"local-result-cache-v1","sha256")

def proof_key(s,parts):
    return fingerprint(dict(context=context(s),proofs=[sorted(p) for p in parts]))

def init(path):
    initialize(path)
    db=connect(path)
    try:db.execute("ALTER TABLE cursors ADD COLUMN result_cache BLOB")
    finally:db.close()

class CachedSnapshot:
    def __init__(self,s,previous,cursors,cached,mode,m):
        self.s=s;self.previous=previous;self.cursors=cursors;self.cached=cached;self.mode=mode;self.m=m
        self.key=None;self.result=None
    def __getattr__(self,k):return getattr(self.s,k)
    def compute(self,cap,shared):
        if shared or not max(0,self.previous)<=cap<=MAX_CAP:raise ValueError("budget")
        t=perf_counter_ns();prior=sum(x.inspected for x in self.cursors)
        packets=[x.advance(cap-max(0,self.previous)) for x in self.cursors]
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        inspected=[p["inspected"] for p in packets];self.m["inspections"]+=sum(inspected)-prior
        self.m["traversal_ns"]+=perf_counter_ns()-t
        if prod(max(1,len(groups(p))) for p in parts)>MAX_PRODUCT:raise ValueError("local_product")
        if self.mode=="cache":
            t=perf_counter_ns();self.key=proof_key(self.s,parts)
            self.m["key_ns"]+=perf_counter_ns()-t
        if self.mode=="cache" and self.cached is not None and self.key==self.cached["proof_key"]:
            t=perf_counter_ns()
            out=bounded_table(self.cached["table"],len(parts),len(self.edges))
            self.m["cache_decode_ns"]+=perf_counter_ns()-t
            self.m["hits"]+=1
        else:
            t=perf_counter_ns();filtered,_=prune(parts,self.edges,self.ix);out,_=resolve(filtered,self.edges,self.ix)
            self.m["join_ns"]+=perf_counter_ns()-t
            self.m["joins"]+=1
        self.result=out
        return out,complete,inspected,parts

class CacheCursor(PersistentCursor):
    def register(self):
        # Parent uses positional INSERT, so explicitly name columns with the added cache.
        db=connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            blob=self.checkpoint(0,-1,[SharedExplorer(self.snapshot.adj,s) for s in self.snapshot.roots])
            db.execute("INSERT OR IGNORE INTO cursors(session,context,seq,cap,blob) VALUES(?,?,?,?,?)",
                       (self.session,context(self.snapshot),0,-1,blob))
            self.restore(self.row(db));db.execute("COMMIT")
        finally:db.close()
    def cache_blob(self):
        db=connect(self.path)
        try:return db.execute("SELECT result_cache FROM cursors WHERE session=?",(self.session,)).fetchone()[0]
        finally:db.close()
    def accept_mode(self,packet,mode):
        start=perf_counter_ns();m=Counter();db=connect(self.path)
        try:
            t=perf_counter_ns();db.execute("BEGIN IMMEDIATE");row=self.row(db);cursors=self.restore(row)
            cached=None
            raw=db.execute("SELECT result_cache FROM cursors WHERE session=?",(self.session,)).fetchone()[0]
            if mode=="cache" and row[1]>0:
                if raw is None:raise ValueError("cache_missing")
                cached=open_body(raw,CACHE_KEY)
                if (cached["v"],cached["session"],cached["context"],cached["seq"],cached["cap"])!=(1,self.session,row[0],row[1],row[2]):raise ValueError("cache_identity")
                # Bind cached key to the restored proof state, not only to a supplied digest.
                if cached["proof_key"]!=proof_key(self.snapshot,[x.proofs for x in cursors]):raise ValueError("cache_proof_state")
            elif raw is not None:raise ValueError("unexpected_cache")
            m["restore_ns"]+=perf_counter_ns()-t
            proxy=CachedSnapshot(self.snapshot,row[2],cursors,cached,mode,m)
            r=Receiver(proxy,self.session,TEST_KEY);r.last,r.cap=row[1:3]
            t=perf_counter_ns();out,state=r.accept(packet)
            m["envelope_and_resolution_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();blob=self.checkpoint(r.last,r.cap,cursors)
            new_cache=None
            if mode=="cache":
                new_cache=seal(dict(v=1,session=self.session,context=row[0],seq=r.last,cap=r.cap,
                    proof_key=proxy.key,table=json.loads(encode_table(out))),CACHE_KEY)
                open_body(new_cache,CACHE_KEY)
            m["serialize_ns"]+=perf_counter_ns()-t
            m["cursor_bytes"]+=len(blob);m["cache_bytes"]+=len(new_cache or b"")
            t=perf_counter_ns()
            db.execute("UPDATE cursors SET seq=?,cap=?,blob=?,result_cache=? WHERE session=?",
                       (r.last,r.cap,blob,new_cache,self.session));db.execute("COMMIT")
            m["commit_ns"]+=perf_counter_ns()-t
        finally:db.close()
        m["total_ns"]+=perf_counter_ns()-start
        return out,state,blob,m

def inject(r,raw,packet):
    db=connect(r.path)
    try:db.execute("UPDATE cursors SET result_cache=? WHERE session=?",(raw,r.session))
    finally:db.close()
    before=r.read()
    try:r.accept_mode(packet,"cache")
    except ValueError:pass
    else:raise AssertionError("accepted corrupt cache")
    assert r.read()==before and r.cache_blob()==raw

def case(rows,roots,edges,cid,folder):
    s=Snapshot(rows,roots,edges);ref=oracle(rows,roots,edges)
    ms={mode:[Counter() for _ in range(REPEATS)] for mode in MODES};rng=Random(142400+cid)
    audit=Counter()
    for rep in range(REPEATS):
        rs={}
        for mode in MODES:
            p=folder/(mode+str(rep)+".db");init(p);rs[mode]=CacheCursor(p,s,"paired");rs[mode].register()
        prev=None
        for seq,cap in enumerate(CAPS,1):
            b=s.body(cap,seq,"paired");packet=seal(b,TEST_KEY);order=list(MODES);rng.shuffle(order);results={}
            old_cache=rs["cache"].cache_blob()
            for mode in order:
                out,state,blob,m=rs[mode].accept_mode(packet,mode)
                ms[mode][rep].update(m);results[mode]=(out,state,blob)
            assert results["cache"]==results["control"]
            assert expand(out)<=ref and state in ("incomplete",status({k for k,_ in ref},True))
            new_cache=rs["cache"].cache_blob();current=open_body(new_cache,CACHE_KEY)
            hit=int(prev is not None and current["proof_key"]==prev)
            assert ms["cache"][rep]["hits"]+ms["cache"][rep]["joins"]==seq
            if rep==0:
                audit["hits"]+=hit;audit["misses"]+=1-hit
                if prev is not None and not hit:audit["changed_proof_states"]+=1
                # Authenticated false completion must fail despite potential cache hit.
                r=rs["cache"];before=r.read()
                bad=seal({**b,"seq":seq+1,"complete":not b["complete"]},TEST_KEY)
                try:r.accept_mode(bad,"cache")
                except ValueError:pass
                else:raise AssertionError("false completion accepted")
                assert r.read()==before and r.cache_blob()==new_cache
                audit["false_completion_rejected"]+=1
                # Use the next sequence with same cap; old cache and tampering must fail before advance.
                next_packet=seal({**b,"seq":seq+1},TEST_KEY)
                inject(r,new_cache[:-1]+bytes([new_cache[-1]^1]),next_packet);audit["corruption_rejected"]+=1
                if old_cache is not None:
                    inject(r,old_cache,next_packet);audit["old_cache_rejected"]+=1
                inject(r,seal({**current,"proof_key":"0"*64},CACHE_KEY),next_packet);audit["wrong_proof_key_rejected"]+=1
                db=connect(r.path)
                try:db.execute("UPDATE cursors SET result_cache=? WHERE session=?",(new_cache,r.session))
                finally:db.close()
            prev=current["proof_key"]
        assert expand(out)==ref
        if rep==0:
            assert audit["hits"]==ms["cache"][rep]["hits"] and audit["misses"]==ms["cache"][rep]["joins"]
    old=next(x for x in rows if x["predicate"]==TERMINAL and x["namespace"]=="main")
    amended=rows+[dict(old,id="m1424-update-"+str(cid),object="new-terminal-"+str(cid),epoch=2)]
    changed=Snapshot(amended,roots,edges)
    r=CacheCursor(rs["cache"].path,changed,"paired")
    try:r.register()
    except ValueError:audit["snapshot_rejected"]+=1
    else:raise AssertionError("old session rebound")
    fresh=CacheCursor(r.path,changed,"updated");fresh.register()
    newout,_,_,m=fresh.accept_mode(seal(changed.body(1024,1,"updated"),TEST_KEY),"cache")
    assert m["joins"]==1 and m["hits"]==0 and expand(newout)==oracle(amended,roots,edges)
    audit["updated_sessions"]+=1
    return ms,audit

def main():
    totals={m:[Counter() for _ in range(REPEATS)] for m in MODES}
    strata={k:{m:[Counter() for _ in range(REPEATS)] for m in MODES} for k in ("wide","random")}
    audit=Counter();i=0
    with TemporaryDirectory(prefix="mcn1424-") as tmp:
        for seed in SEEDS:
            fixtures=[("wide",wide_fixture(seed,3,8,k)) for k in WIDE_KINDS]+[("random",random_fixture(seed,3,"wide",k)) for k in KINDS]
            for kind,args in fixtures:
                i+=1;folder=Path(tmp)/str(i);folder.mkdir()
                ms,a=case(*args,i,folder);audit.update(a)
                for mode in MODES:
                    for rep in range(REPEATS):
                        totals[mode][rep].update(ms[mode][rep]);strata[kind][mode][rep].update(ms[mode][rep])
    def summarize(t):
        return {m:{k:median([r[k] for r in t[m]]) for k in sorted(set().union(*(set(r) for r in t[m])))} for m in MODES}
    summary={"all":summarize(totals),**{k:summarize(v) for k,v in strata.items()}}
    a=summary["all"]
    gate=dict(correctness=True,cache_identity=True,
        joins=a["cache"]["joins"]<=.7*a["control"]["joins"],
        latency=a["cache"]["total_ns"]<=.95*a["control"]["total_ns"],
        stratum_latency=all(v["cache"]["total_ns"]<=1.05*v["control"]["total_ns"] for k,v in summary.items() if k!="all"),
        cursor_bytes=a["cache"]["cursor_bytes"]==a["control"]["cursor_bytes"])
    assert i==22 and audit["hits"]+audit["misses"]==110 and audit["changed_proof_states"]>0
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        provider_calls=0,unsafe=0,cases=i,checkpoints=i*len(CAPS),repeats=REPEATS,summary=summary,
        audit=dict(audit),rounds={m:[dict(x) for x in totals[m]] for m in MODES},gate=gate,pass_gate=all(gate.values())),sort_keys=True))
if __name__=="__main__":main()
