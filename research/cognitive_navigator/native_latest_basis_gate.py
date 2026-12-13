"""M13.14P: atomic archived observation chunks plus materialized recovery basis."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from bdr.atomic import Operation,DurabilityMode
from .native_checkpoint import StateStore,CheckpointError,canonical,digest
from .latest_slot_recovery_gate import Basis,core,projection,REGIMES,WIDTHS,STEPS
from .budgeted_route_discovery_gate import Explorer,fixture,LIMIT
from .append_dependency_reuse_gate import CAP,CUTOFF
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-native-latest-basis-v1"
HEAD=PROTOCOL+":head"
BASIS=PROTOCOL+":basis"
SEEDS=(141401,141402)

class BasisStore(StateStore):
    @staticmethod
    def chunk_key(step):return PROTOCOL+":chunk:"+str(step)
    def read(self,key):
        raw=self.db.get(key)
        if raw is None:raise CheckpointError("missing record")
        try:
            obj=json.loads(raw)
            if canonical(obj)!=raw:raise CheckpointError("noncanonical record")
            return obj,raw
        except (ValueError,TypeError) as e:raise CheckpointError("invalid record") from e
    def meta(self):
        if self.db.get(HEAD) is None:
            if self.db.last_sequence()!=0:raise CheckpointError("missing head")
            return None
        h,_=self.read(HEAD)
        if set(h)!={"format","run","step","next_seq","chain","basis_sha"} or h["format"]!=PROTOCOL:
            raise CheckpointError("invalid head")
        step=h["step"]
        if type(step)!=int or not 0<=step<=STEPS or self.db.last_sequence()!=step+1 or self.db.durable_sequence()!=step+1:
            raise CheckpointError("invalid durable sequence")
        return h
    def fast(self,identity):
        h=self.meta()
        if h is None:return None
        if h["run"]!=identity:raise CheckpointError("run mismatch")
        obj,raw=self.read(BASIS)
        if digest(raw)!=h["basis_sha"] or obj["next_seq"]!=h["next_seq"]:
            raise CheckpointError("basis mismatch")
        try:b=Basis.decode(obj)
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:raise CheckpointError("invalid basis") from e
        return b
    def archive(self,identity):
        h=self.meta()
        if h is None:return []
        if h["run"]!=identity:raise CheckpointError("run mismatch")
        rows=[];ids=set();prev=None
        for step in range(h["step"]+1):
            c,raw=self.read(self.chunk_key(step))
            if set(c)!={"format","run","step","start","prev","rows"} or c["format"]!=PROTOCOL or c["run"]!=identity or c["step"]!=step or c["start"]!=len(rows) or c["prev"]!=prev:
                raise CheckpointError("invalid archive chain")
            if not c["rows"] or step and len(c["rows"])!=2:raise CheckpointError("invalid chunk")
            for r in c["rows"]:
                if r["id"] in ids:raise CheckpointError("duplicate evidence")
                rows.append(r);ids.add(r["id"])
            prev=digest(raw)
        if prev!=h["chain"] or len(rows)!=h["next_seq"]:raise CheckpointError("archive mismatch")
        return rows
    def append(self,identity,step,delta):
        h=self.meta()
        if type(step)!=int or not 0<=step<=STEPS or not delta:raise CheckpointError("invalid append")
        if h is not None:
            if h["run"]!=identity:raise CheckpointError("run mismatch")
            if step==h["step"]:
                c,_=self.read(self.chunk_key(step))
                if c["rows"]!=delta:raise CheckpointError("conflicting duplicate")
                return False
            if step!=h["step"]+1 or len(delta)!=2:raise CheckpointError("invalid append ordinal")
            # Full archive read is charged to write-side validation, not hidden
            # as fast recovery. No claim of constant-cost writes.
            prior=self.archive(identity);b=self.fast(identity)
            ids={r["id"] for r in prior};start=len(prior);prev=h["chain"]
        else:
            if step!=0:raise CheckpointError("initial chunk required")
            b=Basis();ids=set();start=0;prev=None
        self.validation_rows=start
        for r in delta:
            if r["id"] in ids:raise CheckpointError("duplicate evidence")
            ids.add(r["id"])
        b.append(delta)
        draw=canonical(dict(format=PROTOCOL,run=identity,step=step,start=start,prev=prev,rows=delta))
        braw=canonical(b.encode())
        head=canonical(dict(format=PROTOCOL,run=identity,step=step,next_seq=b.next_seq,chain=digest(draw),basis_sha=digest(braw)))
        if self.db.get(self.chunk_key(step)) is not None:raise CheckpointError("existing chunk")
        receipt=self.db.write_batch([Operation.put(self.chunk_key(step),draw),Operation.put(BASIS,braw),Operation.put(HEAD,head)],durability=DurabilityMode.BATCH_SYNC)
        if not receipt.durable or receipt.operations!=3 or receipt.sequence!=step+1 or self.db.durable_sequence()!=step+1:raise CheckpointError("invalid durable ACK")
        self.archive_bytes=len(draw);self.basis_bytes=len(braw);self.head_bytes=len(head)
        return True

def stream(seed,width,regime):
    initial,source,_=fixture(seed,"convergent",width)
    rng=Random(seed*31+width*7+REGIMES.index(regime))
    def token():return "extra"+format(rng.getrandbits(64),"016x")
    rows=[]
    for r in initial:
        if regime!="stable" and r["namespace"]=="main":
            for _ in range(4 if regime=="historical" else 2):rows.append(dict(r,id=token(),epoch=0,object=token()))
    rows+=deepcopy(initial)
    leaf=next(r["subject"] for r in initial if r["predicate"]==TERMINAL and r["namespace"]=="main")
    terminal=next(r["object"] for r in initial if r["subject"]==leaf and r["predicate"]==TERMINAL and r["namespace"]=="main")
    chunks=[rows];latest=terminal
    for step in range(1,STEPS+1):
        delta=[]
        def add(s,p,o,epoch=1,ns="main"):
            delta.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=token()))
        if regime=="stable":add(leaf,TERMINAL,terminal);add(token(),"mentions",token())
        elif regime=="historical":add(leaf,TERMINAL,token(),0);add(source,"connected_to",token(),0)
        elif regime=="conflict":
            if step in (2,6):
                latest=token();add(leaf,TERMINAL,latest,2 if step==2 else 3)
            elif step in (3,7):add(leaf,TERMINAL,latest,2 if step==3 else 3)
            elif step in (1,5,9):add(leaf,TERMINAL,token(),(step+3)//4)
            else:add(leaf,TERMINAL,token(),0)
            add(token(),"mentions",token())
        else:
            phase=(step-1)%4
            if phase==0:add(leaf,TERMINAL,token(),4)
            elif phase==1:add(leaf,TERMINAL,token(),1,"other")
            elif phase==2:add(source,"mentions",token())
            else:add(leaf,TERMINAL,token(),0)
            add(token(),"connected_to",token())
        chunks.append(delta)
    return source,chunks

def reject(fn):
    try:fn()
    except CheckpointError:return 1
    raise AssertionError("invalid state accepted")

def case(root,seed,width,regime):
    source,chunks=stream(seed,width,regime)
    identity=digest(canonical(dict(protocol=PROTOCOL,source=source,cutoff=CUTOFF,initial=chunks[0])))
    rows=[]
    m=dict(cases=1,checkpoints=0,updates=0,exact_projection=0,exact_conflicts=0,exact_packets=0,exact_proofs=0,
           archive_exact=0,duplicate_checks=0,negative_checks=0,full_rows=0,basis_rows=0,write_validation_rows=0,
           archive_value_bytes=0,basis_value_bytes=0,head_value_bytes=0,wal_bytes=0,fast_ns=0,full_ns=0,save_ns=0,
           conflicted_snapshots=0)
    for step,delta in enumerate(chunks):
        with BasisStore(root) as store:
            t=perf_counter_ns();assert store.append(identity,step,delta);m["save_ns"]+=perf_counter_ns()-t
            m["write_validation_rows"]+=store.validation_rows
            m["archive_value_bytes"]+=store.archive_bytes;m["basis_value_bytes"]+=store.basis_bytes;m["head_value_bytes"]+=store.head_bytes
            assert not store.append(identity,step,delta);m["duplicate_checks"]+=1
            if step==1:
                m["negative_checks"]+=reject(lambda:store.fast("wrong-run"))
                m["negative_checks"]+=reject(lambda:store.append(identity,step+2,delta))
                bad=deepcopy(delta);bad[0]["object"]="conflicting"
                m["negative_checks"]+=reject(lambda:store.append(identity,step,bad))
                m["negative_checks"]+=reject(lambda:store.append(identity,step+1,delta))
        rows.extend(deepcopy(delta))
        with BasisStore(root) as store:
            t=perf_counter_ns();b=store.fast(identity);compact=b.rows();small=core(compact);sa=projection(small);sc=small.conflicts(namespace="main",epoch=CUTOFF);m["fast_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();archive=store.archive(identity);full=core(archive);fa=projection(full);fc=full.conflicts(namespace="main",epoch=CUTOFF);m["full_ns"]+=perf_counter_ns()-t
            assert archive==rows;m["archive_exact"]+=1
            expected=Basis();expected.append(archive);assert b.encode()==expected.encode()
            assert sa==fa;m["exact_projection"]+=1
            assert sc==fc;m["exact_conflicts"]+=1;m["conflicted_snapshots"]+=int(bool(fc))
            a=Explorer(sa,source);f=Explorer(fa,source);a.advance(CAP);f.advance(CAP)
            assert a.packet()==f.packet() and a.frames==f.frames;m["exact_packets"]+=1
            a.advance(100000);assert a.packet()["complete"] and a.proofs==reference(archive,source,CUTOFF,TRANSIT,TERMINAL,LIMIT);m["exact_proofs"]+=1
            m["full_rows"]+=len(archive);m["basis_rows"]+=len(compact);m["checkpoints"]+=1;m["updates"]+=int(step>0)
    m["wal_bytes"]=(root/"atomic.bdw4").stat().st_size
    return m

def main():
    groups=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-native-basis-") as tmp:
        for seed in SEEDS:
            for width in WIDTHS:
                for regime in REGIMES:groups[regime].append(case(Path(tmp)/f"{seed}-{width}-{regime}",seed,width,regime))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()};summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==16 and a["updates"]==192
    assert a["checkpoints"]==a["exact_projection"]==a["exact_conflicts"]==a["exact_packets"]==a["exact_proofs"]==a["archive_exact"]==a["duplicate_checks"]==208
    assert a["negative_checks"]==64 and a["basis_rows"]<a["full_rows"] and a["conflicted_snapshots"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
