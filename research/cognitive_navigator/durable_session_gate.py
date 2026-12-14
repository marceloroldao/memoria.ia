"""M14.21: durable session replay guard and crash recovery (research only)."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json,os,sqlite3,subprocess,sys
from .snapshot_envelope_gate import Snapshot,Receiver,seal,TEST_KEY,open_body
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS,PROFILES
from .generic_constraint_graph_gate import expand,independent,status
from .typed_endpoint_discovery_gate import reference_active
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .budgeted_route_discovery_gate import LIMIT
from .global_conjunctive_budget_gate import CUTOFF

PROTOCOL="mcn-durable-session-v1"
SEEDS=(142103,142119)

def connect(path):
    db=sqlite3.connect(path,timeout=15,isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA foreign_keys=ON")
    return db

def initialize(path):
    db=connect(path)
    try:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0]=="wal"
        db.executescript("""
        CREATE TABLE sessions(session TEXT PRIMARY KEY, context TEXT NOT NULL,
          seq INTEGER NOT NULL DEFAULT 0, cap INTEGER NOT NULL DEFAULT -1);
        CREATE TABLE checkpoints(session TEXT NOT NULL REFERENCES sessions(session),
          seq INTEGER NOT NULL, cap INTEGER NOT NULL, digest TEXT NOT NULL,
          packet BLOB NOT NULL, PRIMARY KEY(session,seq));
        """)
    finally:db.close()

def context(snapshot):
    return json.dumps([snapshot.scope,snapshot.epoch,snapshot.snapshot,snapshot.goal],separators=(",",":"))

class DurableReceiver:
    def __init__(self,path,snapshot,session,key):
        self.path=path;self.snapshot=snapshot;self.session=session;self.key=key
    def register(self):
        db=connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO sessions(session,context) VALUES(?,?)",(self.session,context(self.snapshot)))
            row=db.execute("SELECT context FROM sessions WHERE session=?",(self.session,)).fetchone()
            if row!=(context(self.snapshot),):raise ValueError("session_context")
            db.execute("COMMIT")
        finally:db.close()
    def state(self):
        db=connect(self.path)
        try:
            row=db.execute("SELECT context,seq,cap FROM sessions WHERE session=?",(self.session,)).fetchone()
            if not row or row[0]!=context(self.snapshot):raise ValueError("session_context")
            return row[1:]
        finally:db.close()
    def accept(self,packet,crash=None):
        db=connect(self.path)
        try:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT context,seq,cap FROM sessions WHERE session=?",(self.session,)).fetchone()
            if not row or row[0]!=context(self.snapshot):raise ValueError("session_context")
            # Transaction serializes validation and advancement, including across processes.
            r=Receiver(self.snapshot,self.session,self.key)
            r.last,r.cap=row[1:]
            out,state=r.accept(packet)
            db.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?)",(self.session,r.last,r.cap,sha256(packet).hexdigest(),packet))
            if crash=="after_insert":os._exit(71)
            db.execute("UPDATE sessions SET seq=?,cap=? WHERE session=?",(r.last,r.cap,self.session))
            if crash=="before_commit":os._exit(72)
            db.execute("COMMIT")
            if crash=="after_commit":os._exit(73)
            return out,state
        finally:db.close()
    def recover(self):
        # Read only; never expose the packet until durable metadata and local replay agree.
        db=connect(self.path)
        try:
            db.execute("BEGIN")
            row=db.execute("SELECT context,seq,cap FROM sessions WHERE session=?",(self.session,)).fetchone()
            if not row or row[0]!=context(self.snapshot):raise ValueError("session_context")
            checkpoints=db.execute("SELECT seq,cap,digest,packet FROM checkpoints WHERE session=? ORDER BY seq",(self.session,)).fetchall()
            if len(checkpoints)!=row[1]:raise ValueError("journal_count")
            r=Receiver(self.snapshot,self.session,self.key);last=None
            for seq,cap,h,packet in checkpoints:
                if sha256(packet).hexdigest()!=h:raise ValueError("journal_digest")
                last=r.accept(packet)
                if (seq,cap)!=(r.last,r.cap):raise ValueError("journal_metadata")
            if (r.last,r.cap)!=row[1:]:raise ValueError("journal_head")
            return last
        finally:db.close()

def reject(receiver,packet):
    prior=receiver.state()
    try:receiver.accept(packet)
    except ValueError:pass
    else:raise AssertionError("accepted invalid packet")
    assert receiver.state()==prior

def child(path,fixture,session,packet,phase):
    rows,roots,edges=json.loads(Path(fixture).read_text())
    r=DurableReceiver(path,Snapshot(rows,roots,edges),session,TEST_KEY)
    r.accept(Path(packet).read_bytes(),phase)

def crash_run(path,fixture,session,packetfile,phase):
    p=subprocess.run([sys.executable,"-m",__name__ if __name__!="__main__" else "research.cognitive_navigator.durable_session_gate",
                      "child",str(path),str(fixture),session,str(packetfile),phase],capture_output=True,timeout=30)
    assert p.returncode=={"after_insert":71,"before_commit":72,"after_commit":73}[phase],(p.returncode,p.stderr.decode())

def oracle(rows,roots,edges):
    ref=[reference(rows,x,CUTOFF,TRANSIT,TERMINAL,LIMIT) for x in roots]
    rec=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    return independent(ref,edges,rec)[0]

def case(rows,roots,edges,cid,path,folder):
    s=Snapshot(rows,roots,edges);name="case-"+str(cid);m=Counter(cases=1)
    f=folder/"fixture.json";f.write_text(json.dumps([rows,roots,edges]))
    # Snapshot goal fingerprint must be identical after JSON tuple/list round trip.
    assert Snapshot(*json.loads(f.read_text())).goal==s.goal
    a=DurableReceiver(path,s,name+"-a",TEST_KEY);b=DurableReceiver(path,s,name+"-b",TEST_KEY)
    a.register();b.register()
    p1=seal(s.body(4,1,a.session),TEST_KEY);p2=seal(s.body(1024,2,a.session),TEST_KEY)
    pb=seal(s.body(4,1,b.session),TEST_KEY)
    assert a.recover() is None and b.recover() is None
    packetfile=folder/"packet.bin";packetfile.write_bytes(p1)
    for phase in ("after_insert","before_commit"):
        crash_run(path,f,a.session,packetfile,phase);m["process_crashes"]+=1
        a=DurableReceiver(path,s,a.session,TEST_KEY)
        assert a.state()==(0,-1) and a.recover() is None
        m["rollback_recovered"]+=1
    crash_run(path,f,a.session,packetfile,"after_commit");m["process_crashes"]+=1
    a=DurableReceiver(path,s,a.session,TEST_KEY)
    first=s.compute(4,False);assert a.state()==(1,4) and a.recover()==(first[0],status(first[0],first[1]))
    m["committed_recovered"]+=1
    reject(a,p1);reject(b,p1);m["replay_rejected"]+=1;m["cross_session_rejected"]+=1
    # Two independent connections race same sequence; exactly one commits.
    def attempt():
        r=DurableReceiver(path,s,a.session,TEST_KEY)
        try:r.accept(p2);return True
        except ValueError:return False
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(attempt),pool.submit(attempt),pool.submit(b.accept,pb)]
        wins=sum(x.result() for x in jobs[:2]);other=jobs[2].result()
    assert wins==1 and b.state()==(1,4) and other==(first[0],status(first[0],first[1]))
    m["same_sequence_races"]+=1;m["race_rejected"]+=1;m["parallel_sessions"]+=1
    a=DurableReceiver(path,s,a.session,TEST_KEY);b=DurableReceiver(path,s,b.session,TEST_KEY)
    final=a.recover()
    assert a.state()==(2,1024) and expand(final[0])==oracle(rows,roots,edges)
    assert b.recover()==(first[0],status(first[0],first[1]))
    reject(a,p2);m["replay_rejected"]+=1
    m["valid_checkpoints"]+=3
    # Authenticated temporal update must not silently inherit the old session.
    old=next(x for x in rows if x["predicate"]==TERMINAL and x["namespace"]=="main")
    amended=rows+[dict(old,id="m1421-update-"+str(cid),object="new-terminal-"+str(cid),epoch=2)]
    new=Snapshot(amended,roots,edges)
    bad=DurableReceiver(path,new,a.session,TEST_KEY)
    try:bad.register()
    except ValueError:m["context_rejected"]+=1
    else:raise AssertionError("session context replaced")
    fresh=DurableReceiver(path,new,name+"-new",TEST_KEY);fresh.register()
    reject(fresh,p2);m["stale_packet_rejected"]+=1
    valid=seal(new.body(1024,1,fresh.session),TEST_KEY)
    assert expand(fresh.accept(valid)[0])==oracle(amended,roots,edges)
    assert fresh.recover()==fresh.recover()
    m["valid_checkpoints"]+=1;m["temporal_sessions"]+=1
    # Tamper one isolated session's recorded packet; recovery fails closed.
    db=connect(path)
    try:db.execute("UPDATE checkpoints SET packet=? WHERE session=? AND seq=1",(b"corrupt",b.session))
    finally:db.close()
    try:b.recover()
    except ValueError:m["corruption_rejected"]+=1
    else:raise AssertionError("corrupt checkpoint recovered")
    assert a.recover()==final and fresh.state()==(1,1024)
    return m

def main():
    if len(sys.argv)>1:
        assert sys.argv[1]=="child";child(*sys.argv[2:]);return
    totals=Counter();i=0;start=perf_counter_ns()
    with TemporaryDirectory(prefix="mcn1421-") as tmp:
        folder=Path(tmp);path=folder/"sessions.db";initialize(path)
        for seed in SEEDS:
            for kind in WIDE_KINDS:
                i+=1;totals.update(case(*wide_fixture(seed,3,4,kind),i,path,folder))
            for kind in KINDS:
                i+=1;totals.update(case(*random_fixture(seed,3,"wide",kind),i,path,folder))
        db=connect(path)
        try:
            assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
            assert db.execute("SELECT count(*) FROM sessions").fetchone()==(3*i,)
            assert db.execute("SELECT count(*) FROM checkpoints").fetchone()==(4*i,)
        finally:db.close()
    assert i==22 and totals["process_crashes"]==66 and totals["valid_checkpoints"]==88
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        provider_calls=0,unsafe=0,elapsed_ns=perf_counter_ns()-start,summary=dict(totals)),sort_keys=True))
if __name__=="__main__":main()
