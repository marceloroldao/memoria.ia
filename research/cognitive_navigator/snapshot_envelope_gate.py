"""M14.20: authenticated, snapshot-bound cognitive packets; local replay verifier."""
from collections import defaultdict,Counter
from copy import deepcopy
from hashlib import sha256
from hmac import digest,compare_digest
from math import prod
from pathlib import Path
from time import perf_counter_ns
import json
from .wire_consumer_parity_gate import encode_table,decode_table
from .factorial_witness_sharing_gate import factorial
from .conservative_abstention_gate import prune_metadata
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import resolve,build_index,expand,independent,status
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS,PROFILES
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-snapshot-envelope-v1"
MAX_BYTES=262144
MAX_FACTORS=4096
MAX_BINDINGS=4096
MAX_MEMBERS=16384
MAX_CAP=1024
MAX_ROWS=4096
MAX_PRODUCT=4096
TEST_KEY=b"mcn-research-test-key-not-for-deployment"
SEEDS=(142003,142019)

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def fingerprint(x):return sha256(canonical(x)).hexdigest()
def unique_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("duplicate_field")
        out[k]=v
    return out
def seal(body,key):
    raw=canonical(body)
    return digest(key,raw,"sha256")+raw
def open_body(packet,key):
    if type(packet) is not bytes or not 32<len(packet)<=MAX_BYTES:raise ValueError("size")
    mac,raw=packet[:32],packet[32:]
    if not compare_digest(mac,digest(key,raw,"sha256")):raise ValueError("auth")
    try:
        obj=json.loads(raw,object_pairs_hook=unique_pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("constant")))
        if canonical(obj)!=raw:raise ValueError("canonical")
    except (RecursionError,UnicodeError,TypeError,OverflowError):raise ValueError("json")
    return obj

def bounded_table(table,n,e):
    if type(table) is not dict or set(table)!={"v","f","b"}:raise ValueError("table")
    f,b=table["f"],table["b"]
    if type(f) is not list or type(b) is not list or len(f)>MAX_FACTORS or len(b)>MAX_BINDINGS:raise ValueError("table_limit")
    members=0
    for fs in f:
        if type(fs) is not list:raise ValueError("factor")
        members+=len(fs)
        if members>MAX_MEMBERS:raise ValueError("member_limit")
        for v in fs:
            if type(v) is list:
                if not 1<=len(v)<=LIMIT or not all(type(x) is str and 1<=len(x)<=128 for x in v):raise ValueError("path_limit")
            elif type(v) is not str or not 1<=len(v)<=128:raise ValueError("member")
    return decode_table(canonical(table).decode(),n,e)

class Snapshot:
    def __init__(self,rows,roots,edges):
        if len(rows)>MAX_ROWS or not 1<=len(roots)<=5 or len(edges)>12:raise ValueError("local_limit")
        self.rows=deepcopy(rows);self.roots=tuple(roots);self.edges=tuple(edges)
        self.scope="main";self.epoch=CUTOFF
        self.snapshot=fingerprint(self.rows)
        self.goal=fingerprint(dict(roots=roots,edges=edges,transit=sorted(TRANSIT),terminal=TERMINAL,depth=LIMIT))
        self.active=projection(core(self.rows))
        self.adj=defaultdict(list)
        for x in self.active:self.adj[x.subject].append(x)
        for es in self.adj.values():es.sort(key=lambda x:x.evidence_id)
        self.ix=build_index((x.subject,x.predicate,x.object,x.evidence_id) for x in self.active)
    def compute(self,cap,shared):
        if type(cap) is not int or not 0<=cap<=MAX_CAP:raise ValueError("budget")
        packets=[SharedExplorer(self.adj,s).advance(cap) for s in self.roots]
        parts=[p["proofs"] for p in packets]
        # Bound the trusted local verification search before materializing solutions.
        if prod(max(1,len(groups(p))) for p in parts)>MAX_PRODUCT:raise ValueError("local_product")
        complete=all(p["complete"] for p in packets)
        inspected=[p["inspected"] for p in packets]
        if shared:
            filtered,_,arcs,counts,_=prune_metadata(parts,self.edges,self.ix)
            out,_=factorial(filtered,self.edges,self.ix,arcs,counts,True,True)
        else:
            filtered,_=prune(parts,self.edges,self.ix)
            out,_=resolve(filtered,self.edges,self.ix)
        return out,complete,inspected,parts
    def body(self,cap,seq,session):
        out,complete,inspected,_=self.compute(cap,True)
        return dict(v=1,session=session,seq=seq,scope=self.scope,epoch=self.epoch,snapshot=self.snapshot,goal=self.goal,
                    cap=cap,inspected=inspected,complete=complete,outcome=status(out,complete),
                    table=json.loads(encode_table(out)))

class Receiver:
    """Single-session, in-memory replay guard; trusted snapshot and local replay."""
    def __init__(self,snapshot,session,key):
        self.snapshot=snapshot;self.session=session;self.key=key;self.last=0;self.cap=-1
    def accept(self,packet):
        b=open_body(packet,self.key);s=self.snapshot
        fields={"v","session","seq","scope","epoch","snapshot","goal","cap","inspected","complete","outcome","table"}
        if type(b) is not dict or set(b)!=fields:raise ValueError("fields")
        if type(b["v"]) is not int or b["v"]!=1:raise ValueError("version")
        if b["session"]!=self.session or b["scope"]!=s.scope or type(b["epoch"]) is not int or b["epoch"]!=s.epoch or b["snapshot"]!=s.snapshot or b["goal"]!=s.goal:raise ValueError("context")
        if type(b["seq"]) is not int or b["seq"]!=self.last+1:raise ValueError("sequence")
        cap=b["cap"]
        if type(cap) is not int or not self.cap<=cap<=MAX_CAP or cap<0:raise ValueError("budget")
        if type(b["inspected"]) is not list or len(b["inspected"])!=len(s.roots) or any(type(x) is not int or not 0<=x<=cap for x in b["inspected"]):raise ValueError("inspection")
        if type(b["complete"]) is not bool or b["outcome"] not in ("unique","ambiguous","unresolved","incomplete"):raise ValueError("state")
        out=bounded_table(b["table"],len(s.roots),len(s.edges))
        expected,complete,inspected,_=s.compute(cap,False)
        if out!=expected or b["complete"]!=complete or b["inspected"]!=inspected or b["outcome"]!=status(expected,complete):raise ValueError("witness_or_state")
        self.last=b["seq"];self.cap=cap
        return out,b["outcome"]

def reject(receiver,packet,counts):
    before=(receiver.last,receiver.cap)
    try:receiver.accept(packet)
    except ValueError as e:counts[str(e)]+=1
    else:raise AssertionError("accepted invalid packet")
    assert (receiver.last,receiver.cap)==before

def case(rows,roots,edges,cid):
    s=Snapshot(rows,roots,edges);session="case-"+str(cid);r=Receiver(s,session,TEST_KEY)
    ref=[reference(rows,x,CUTOFF,TRANSIT,TERMINAL,LIMIT) for x in roots]
    records=[(x["subject"],x["predicate"],x["object"],x["id"]) for x in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records);expected={k for k,_ in full}
    counts=Counter();metrics=Counter(cases=1)
    for seq,cap in enumerate((4,1024),1):
        b=s.body(cap,seq,session);packet=seal(b,TEST_KEY)
        mutations={"version":{"v":2},"session":{"session":"other"},"scope":{"scope":"other"},
            "epoch":{"epoch":s.epoch-1},"snapshot":{"snapshot":"0"*64},"goal":{"goal":"0"*64},
            "sequence":{"seq":seq+1},"budget":{"cap":MAX_CAP+1},"inspection":{"inspected":[cap+1]*len(roots)},
            "completion":{"complete":not b["complete"]},"outcome":{"outcome":"unresolved" if b["outcome"]!="unresolved" else "unique"}}
        if seq==2:mutations["backward_budget"]={"cap":0}
        for name,patch in mutations.items():
            reject(r,seal({**b,**patch},TEST_KEY),counts);metrics["mutations"]+=1
        t=deepcopy(b["table"]);t["f"]=[["p"]]*(MAX_FACTORS+1)
        reject(r,seal({**b,"table":t},TEST_KEY),counts)
        t=deepcopy(b["table"]);t["b"]=[[]]*(MAX_BINDINGS+1)
        reject(r,seal({**b,"table":t},TEST_KEY),counts)
        if b["table"]["b"]:
            t=deepcopy(b["table"]);t["b"].pop()
            reject(r,seal({**b,"table":t},TEST_KEY),counts)
            t=deepcopy(b["table"]);t["b"][0][1][0]=len(t["f"])
            reject(r,seal({**b,"table":t},TEST_KEY),counts)
            t=deepcopy(b["table"]);t["f"][t["b"][0][1][0]]=[["forged-evidence"]]
            reject(r,seal({**b,"table":t},TEST_KEY),counts)
        reject(r,packet[:32]+packet[32:]+b" ",counts)
        reject(r,b"x"*(MAX_BYTES+1),counts)
        raw=b'{"v":1,"v":1}'
        reject(r,digest(TEST_KEY,raw,"sha256")+raw,counts)
        start=perf_counter_ns();out,state=r.accept(packet);metrics["verify_ns"]+=perf_counter_ns()-start
        _,complete,_,parts=s.compute(cap,False)
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(len(roots)))}
        assert expand(out)==partial and state in ("incomplete",status(expected,True))
        reject(r,packet,counts)
        metrics["checkpoints"]+=1;metrics["bytes"]+=len(packet);metrics["partial"]+=int(not complete)
    assert complete and expand(out)==full
    # Actual same-cutoff temporal update: replace a terminal value with a newer observation.
    old=next(x for x in rows if x["predicate"]==TERMINAL and x["namespace"]=="main")
    amended=rows+[dict(old,id="temporal-update-"+str(cid),object="new-terminal-"+str(cid),epoch=2)]
    new=Snapshot(amended,roots,edges);rr=Receiver(new,session,TEST_KEY)
    reject(rr,seal(s.body(1024,1,session),TEST_KEY),counts)
    newout,_=rr.accept(seal(new.body(1024,1,session),TEST_KEY))
    assert expand(newout)==independent([reference(amended,x,CUTOFF,TRANSIT,TERMINAL,LIMIT) for x in roots],edges,[(x["subject"],x["predicate"],x["object"],x["id"]) for x in reference_active(amended,CUTOFF)])[0]
    metrics["temporal_updates"]=1
    metrics["changed_results"]=int(newout!=out)
    metrics["rejected"]=sum(counts.values())
    return metrics,counts

def main():
    totals=Counter();reasons=Counter();i=0
    for seed in SEEDS:
        for w in (4,8):
            for kind in WIDE_KINDS:
                i+=1;a,b=case(*wide_fixture(seed,3,w,kind),i);totals.update(a);reasons.update(b)
        for profile in PROFILES:
            for kind in KINDS:
                i+=1;a,b=case(*random_fixture(seed,3,profile,kind),i);totals.update(a);reasons.update(b)
    assert i==44 and totals["checkpoints"]==88 and totals["temporal_updates"]==44 and totals["changed_results"]>0
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        provider_calls=0,unsafe=0,summary=dict(totals),rejections=dict(reasons)),sort_keys=True))
if __name__=="__main__":main()
