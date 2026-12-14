"""M14.22: locally authenticated durable cursor reuse, independent full replay control."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from hmac import digest
from math import prod
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from .snapshot_envelope_gate import Snapshot,Receiver,seal,open_body,TEST_KEY,MAX_CAP,MAX_PRODUCT
from .durable_session_gate import connect,context,oracle
from .conjunctive_goals_gate import SharedExplorer,groups
from .generic_constraint_graph_gate import resolve,expand,status
from .generic_domain_propagation_gate import prune
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS
from .variable_route_discovery_gate import TERMINAL

PROTOCOL="mcn-incremental-durable-cursor-v1"
SEEDS=(142203,142219)
CAPS=(4,16,64,256,1024)
CURSOR_KEY=digest(TEST_KEY,b"local-cursor-v1","sha256")

def initialize(path):
    db=connect(path)
    try:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0]=="wal"
        db.execute("CREATE TABLE cursors(session TEXT PRIMARY KEY, context TEXT NOT NULL, seq INTEGER NOT NULL, cap INTEGER NOT NULL, blob BLOB NOT NULL)")
    finally:db.close()

class ResumeSnapshot:
    def __init__(self,snapshot,cap,cursors):
        self.snapshot_obj=snapshot;self.previous=cap;self.cursors=cursors;self.delta=0
    def __getattr__(self,k):return getattr(self.snapshot_obj,k)
    def compute(self,cap,shared):
        if shared or not max(0,self.previous)<=cap<=MAX_CAP:raise ValueError("cursor_budget")
        prior=sum(x.inspected for x in self.cursors)
        packets=[x.advance(cap-max(0,self.previous)) for x in self.cursors]
        parts=[p["proofs"] for p in packets]
        if prod(max(1,len(groups(p))) for p in parts)>MAX_PRODUCT:raise ValueError("local_product")
        complete=all(p["complete"] for p in packets);inspected=[p["inspected"] for p in packets]
        self.delta=sum(inspected)-prior
        filtered,_=prune(parts,self.edges,self.ix)
        out,_=resolve(filtered,self.edges,self.ix)
        return out,complete,inspected,parts

class PersistentCursor:
    def __init__(self,path,snapshot,session):
        self.path=path;self.snapshot=snapshot;self.session=session
    def checkpoint(self,seq,cap,cursors):
        body=dict(v=1,session=self.session,context=context(self.snapshot),seq=seq,cap=cap,
                  cursors=[dict(frames=x.frames,proofs=sorted(x.proofs),inspected=x.inspected) for x in cursors])
        blob=seal(body,CURSOR_KEY)
        # The same maximum accepted by open_body also limits the local cache.
        open_body(blob,CURSOR_KEY)
        return blob
    def restore(self,row):
        ctx,seq,cap,blob=row
        if ctx!=context(self.snapshot):raise ValueError("cursor_context")
        b=open_body(blob,CURSOR_KEY)
        if (b["v"],b["session"],b["context"],b["seq"],b["cap"])!=(1,self.session,ctx,seq,cap):raise ValueError("cursor_identity")
        if len(b["cursors"])!=len(self.snapshot.roots):raise ValueError("cursor_roots")
        cursors=[]
        for root,state in zip(self.snapshot.roots,b["cursors"]):
            x=SharedExplorer(self.snapshot.adj,root)
            x.frames=[(node,tuple(nodes),tuple(ids),i) for node,nodes,ids,i in state["frames"]]
            x.proofs={(e,tuple(p)) for e,p in state["proofs"]}
            x.inspected=state["inspected"]
            if type(x.inspected) is not int or not 0<=x.inspected<=max(0,cap):raise ValueError("cursor_count")
            cursors.append(x)
        return cursors
    def register(self):
        db=connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            blob=self.checkpoint(0,-1,[SharedExplorer(self.snapshot.adj,s) for s in self.snapshot.roots])
            db.execute("INSERT OR IGNORE INTO cursors VALUES(?,?,?,?,?)",(self.session,context(self.snapshot),0,-1,blob))
            self.restore(self.row(db))
            db.execute("COMMIT")
        finally:db.close()
    def row(self,db):
        row=db.execute("SELECT context,seq,cap,blob FROM cursors WHERE session=?",(self.session,)).fetchone()
        if row is None:raise ValueError("missing_session")
        return row
    def read(self):
        db=connect(self.path)
        try:return self.row(db)
        finally:db.close()
    def accept(self,packet):
        db=connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            row=self.row(db);cursors=self.restore(row)
            resumed=ResumeSnapshot(self.snapshot,row[2],cursors)
            r=Receiver(resumed,self.session,TEST_KEY);r.last,r.cap=row[1:3]
            out,state=r.accept(packet)
            blob=self.checkpoint(r.last,r.cap,cursors)
            db.execute("UPDATE cursors SET seq=?,cap=?,blob=? WHERE session=?",(r.last,r.cap,blob,self.session))
            db.execute("COMMIT")
            return out,state,resumed.delta,len(blob)
        finally:db.close()

def reject(r,packet):
    prior=r.read()
    try:r.accept(packet)
    except ValueError:pass
    else:raise AssertionError("accepted invalid checkpoint")
    assert r.read()==prior

def case(rows,roots,edges,cid,path):
    s=Snapshot(rows,roots,edges);session="case-"+str(cid);m=Counter(cases=1)
    r=PersistentCursor(path,s,session);r.register()
    baseline=Receiver(s,session,TEST_KEY)
    ref=oracle(rows,roots,edges)
    for seq,cap in enumerate(CAPS,1):
        b=s.body(cap,seq,session);packet=seal(b,TEST_KEY)
        prior=r.read()
        # Reject a correctly authenticated but false completion claim; no cursor advances durably.
        reject(r,seal({**b,"complete":not b["complete"]},TEST_KEY));m["false_completion_rejected"]+=1
        t=perf_counter_ns();expected,state=baseline.accept(packet);m["full_verify_ns"]+=perf_counter_ns()-t
        # Reopen from storage on every checkpoint; no previous cursor object retained.
        r=PersistentCursor(path,s,session)
        t=perf_counter_ns();out,result,delta,size=r.accept(packet);m["resume_durable_ns"]+=perf_counter_ns()-t
        assert out==expected and result==state
        assert r.read()[1:3]==(seq,cap)
        assert expand(out)<=ref and result in ("incomplete",status({k for k,_ in ref},True))
        m["full_inspections"]+=sum(b["inspected"]);m["resume_inspections"]+=delta
        m["checkpoint_bytes"]+=size;m["max_checkpoint_bytes"]=max(m["max_checkpoint_bytes"],size)
        m["checkpoints"]+=1
        reject(r,packet);m["replay_rejected"]+=1
        # Substitute a previous valid authenticated cache blob without changing the durable head.
        db=connect(path);valid=r.read()
        try:db.execute("UPDATE cursors SET blob=? WHERE session=?",(prior[3],session))
        finally:db.close()
        reject(r,packet);m["old_cache_rejected"]+=1
        db=connect(path)
        try:db.execute("UPDATE cursors SET blob=? WHERE session=?",(valid[3],session))
        finally:db.close()
    assert expand(out)==ref and b["complete"]
    assert m["resume_inspections"]==sum(b["inspected"])
    old=next(x for x in rows if x["predicate"]==TERMINAL and x["namespace"]=="main")
    amended=rows+[dict(old,id="m1422-update-"+str(cid),object="new-terminal-"+str(cid),epoch=2)]
    new=Snapshot(amended,roots,edges)
    changed=PersistentCursor(path,new,session)
    try:changed.register()
    except ValueError:m["snapshot_rejected"]+=1
    else:raise AssertionError("stale snapshot reused")
    # A new session starts at zero and is independently verified against updated facts.
    fresh=PersistentCursor(path,new,session+"-new");fresh.register()
    out,_,_,_=fresh.accept(seal(new.body(1024,1,fresh.session),TEST_KEY))
    assert expand(out)==oracle(amended,roots,edges)
    m["updated_sessions"]+=1
    # Corruption of the local cache must fail closed, not silently skip a frontier.
    db=connect(path);valid=r.read()
    try:db.execute("UPDATE cursors SET blob=? WHERE session=?",(valid[3][:-1]+b"!",session))
    finally:db.close()
    reject(r,packet);m["corrupt_cache_rejected"]+=1
    assert fresh.read()[1:3]==(1,1024)
    return m

def main():
    totals=Counter();i=0;peak=0
    with TemporaryDirectory(prefix="mcn1422-") as tmp:
        path=Path(tmp)/"cursor.db";initialize(path)
        for seed in SEEDS:
            for w in (4,8):
                for kind in WIDE_KINDS:
                    i+=1;m=case(*wide_fixture(seed,3,w,kind),i,path);peak=max(peak,m.pop("max_checkpoint_bytes"));totals.update(m)
            for kind in KINDS:
                i+=1;m=case(*random_fixture(seed,3,"wide",kind),i,path);peak=max(peak,m.pop("max_checkpoint_bytes"));totals.update(m)
        db=connect(path)
        try:assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        finally:db.close()
    totals["max_checkpoint_bytes"]=peak
    assert i==34 and totals["checkpoints"]==170 and totals["resume_inspections"]<totals["full_inspections"]
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
          provider_calls=0,unsafe=0,summary=dict(totals)),sort_keys=True))
if __name__=="__main__":main()
