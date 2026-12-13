"""M13.15P: atomic per-slot materialization and persistent observation ID index."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from bdr.atomic import Operation,DurabilityMode
from .native_checkpoint import CheckpointError,canonical,digest
from .native_latest_basis_gate import BasisStore,HEAD,BASIS,PROTOCOL as ARCHIVE_FORMAT,stream,SEEDS,WIDTHS,REGIMES,reject
from .latest_slot_recovery_gate import Basis,core,projection,STEPS
from .append_dependency_reuse_gate import CAP,CUTOFF
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-native-sharded-basis-v1"

class ShardedStore(BasisStore):
    # Separate scratch directory from BasisStore; archive encoding is unchanged,
    # but BASIS now holds a manifest rather than the full materialized basis.
    @staticmethod
    def slot_key(s,p):return PROTOCOL+":slot:"+digest(canonical([s,p]))
    @staticmethod
    def id_key(eid):return PROTOCOL+":id:"+digest(canonical(eid))
    def manifest(self,h):
        obj,raw=self.read(BASIS)
        if digest(raw)!=h["basis_sha"] or set(obj)!={"format","next_seq","slots"} or obj["format"]!=PROTOCOL or obj["next_seq"]!=h["next_seq"]:
            raise CheckpointError("invalid manifest")
        entries={}
        for s,p,sha in obj["slots"]:
            k=(s,p)
            if k in entries:raise CheckpointError("duplicate slot")
            entries[k]=sha
        if obj["slots"]!=[[s,p,sha] for (s,p),sha in sorted(entries.items())]:raise CheckpointError("noncanonical manifest order")
        return entries
    def slot(self,k,sha,next_seq):
        obj,raw=self.read(self.slot_key(*k))
        if digest(raw)!=sha or obj[:2]!=list(k):raise CheckpointError("invalid slot identity")
        try:Basis.decode(dict(next_seq=next_seq,slots=[obj]))
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:raise CheckpointError("invalid slot") from e
        return obj
    def fast(self,identity):
        h=self.meta()
        if h is None:return None
        if h["run"]!=identity:raise CheckpointError("run mismatch")
        entries=self.manifest(h)
        slots=[self.slot(k,sha,h["next_seq"]) for k,sha in sorted(entries.items())]
        try:return Basis.decode(dict(next_seq=h["next_seq"],slots=slots))
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:raise CheckpointError("invalid combined basis") from e
    def append(self,identity,step,delta):
        h=self.meta()
        if type(step)!=int or not 0<=step<=STEPS or not delta:raise CheckpointError("invalid append")
        if h is not None:
            if h["run"]!=identity:raise CheckpointError("run mismatch")
            if step==h["step"]:
                c,_=self.read(self.chunk_key(step))
                if c["rows"]!=delta:raise CheckpointError("conflicting duplicate")
                return False
            if step!=h["step"]+1 or len(delta)!=2:raise CheckpointError("invalid ordinal")
            entries=self.manifest(h);start=h["next_seq"];prev=h["chain"]
        else:
            if step!=0:raise CheckpointError("initial chunk required")
            entries={};start=0;prev=None
        writes={};pending={};seen=set();self.slot_reads=0
        for i,r in enumerate(delta,start):
            eid=r["id"];ik=self.id_key(eid)
            if eid in seen or ik in writes or self.db.get(ik) is not None:raise CheckpointError("duplicate evidence or hash collision")
            seen.add(eid);writes[ik]=canonical(dict(id=eid,sequence=i))
            if r["namespace"]!="main" or r["epoch"]>CUTOFF:continue
            k=(r["subject"],r["predicate"]);epoch=r["epoch"]
            if k not in pending:
                if k in entries:
                    pending[k]=self.slot(k,entries[k],start);self.slot_reads+=1
                else:pending[k]=None
            old=pending[k]
            if old is None or epoch>old[2]:pending[k]=[k[0],k[1],epoch,[[i,r]]]
            elif epoch==old[2]:old[3].append([i,r])
        self.id_bytes=sum(map(len,writes.values()));self.id_lookups=len(delta)
        self.slot_bytes=0;self.slot_writes=0
        for k,obj in sorted(pending.items()):
            raw=canonical(obj);sha=digest(raw)
            if entries.get(k)==sha:continue
            key=self.slot_key(*k)
            if k not in entries and self.db.get(key) is not None:raise CheckpointError("slot collision")
            if key in writes:raise CheckpointError("duplicate slot key")
            entries[k]=sha;writes[key]=raw
            self.slot_bytes+=len(raw);self.slot_writes+=1
        next_seq=start+len(delta)
        manifest=canonical(dict(format=PROTOCOL,next_seq=next_seq,slots=[[s,p,sha] for (s,p),sha in sorted(entries.items())]))
        draw=canonical(dict(format=ARCHIVE_FORMAT,run=identity,step=step,start=start,prev=prev,rows=delta))
        head=canonical(dict(format=ARCHIVE_FORMAT,run=identity,step=step,next_seq=next_seq,chain=digest(draw),basis_sha=digest(manifest)))
        ck=self.chunk_key(step)
        if self.db.get(ck) is not None:raise CheckpointError("existing chunk")
        writes.update({ck:draw,BASIS:manifest,HEAD:head})
        receipt=self.db.write_batch([Operation.put(k,v) for k,v in writes.items()],durability=DurabilityMode.BATCH_SYNC)
        if not receipt.durable or receipt.operations!=len(writes) or receipt.sequence!=step+1 or self.db.durable_sequence()!=step+1:
            raise CheckpointError("invalid durable ACK")
        self.archive_bytes=len(draw);self.manifest_bytes=len(manifest);self.head_bytes=len(head)
        self.value_bytes=sum(map(len,writes.values()));self.key_bytes=sum(len(k.encode()) for k in writes)
        self.operations=len(writes)
        return True

def case(root,seed,width,regime):
    source,chunks=stream(seed,width,regime)
    identity=digest(canonical(dict(protocol=PROTOCOL,source=source,cutoff=CUTOFF,initial=chunks[0])))
    rows=[];a_root=root/"whole";b_root=root/"sharded"
    m=dict(cases=1,updates=0,checkpoints=0,exact=0,archive_exact=0,proofs_exact=0,
        duplicates=0,negative_checks=0,whole_values=0,sharded_values=0,whole_key_bytes=0,sharded_key_bytes=0,
        whole_operations=0,sharded_operations=0,whole_basis_bytes=0,sharded_slot_bytes=0,
        manifest_bytes=0,id_bytes=0,id_lookups=0,slot_reads=0,slot_writes=0,whole_validation_rows=0,
        whole_save_ns=0,sharded_save_ns=0,whole_recovery_ns=0,sharded_recovery_ns=0,
        whole_wal=0,sharded_wal=0,conflicted_snapshots=0)
    for step,delta in enumerate(chunks):
        with BasisStore(a_root) as a,ShardedStore(b_root) as b:
            t=perf_counter_ns();assert a.append(identity,step,delta);m["whole_save_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();assert b.append(identity,step,delta);m["sharded_save_ns"]+=perf_counter_ns()-t
            m["whole_values"]+=a.archive_bytes+a.basis_bytes+a.head_bytes
            m["whole_key_bytes"]+=sum(len(k.encode()) for k in (a.chunk_key(step),BASIS,HEAD))
            m["whole_operations"]+=3;m["whole_basis_bytes"]+=a.basis_bytes;m["whole_validation_rows"]+=a.validation_rows
            m["sharded_values"]+=b.value_bytes;m["sharded_key_bytes"]+=b.key_bytes;m["sharded_operations"]+=b.operations
            m["sharded_slot_bytes"]+=b.slot_bytes;m["manifest_bytes"]+=b.manifest_bytes;m["id_bytes"]+=b.id_bytes
            m["id_lookups"]+=b.id_lookups;m["slot_reads"]+=b.slot_reads;m["slot_writes"]+=b.slot_writes
            assert not a.append(identity,step,delta) and not b.append(identity,step,delta);m["duplicates"]+=1
            if step==1:
                m["negative_checks"]+=reject(lambda:b.fast("wrong-run"))
                m["negative_checks"]+=reject(lambda:b.append(identity,step+2,delta))
                bad=deepcopy(delta);bad[0]["object"]="conflicting"
                m["negative_checks"]+=reject(lambda:b.append(identity,step,bad))
                m["negative_checks"]+=reject(lambda:b.append(identity,step+1,delta))
        rows.extend(deepcopy(delta))
        with BasisStore(a_root) as a,ShardedStore(b_root) as b:
            t=perf_counter_ns();ab=a.fast(identity);ac=core(ab.rows());ap=projection(ac);af=ac.conflicts(namespace="main",epoch=CUTOFF);m["whole_recovery_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();bb=b.fast(identity);bc=core(bb.rows());bp=projection(bc);bf=bc.conflicts(namespace="main",epoch=CUTOFF);m["sharded_recovery_ns"]+=perf_counter_ns()-t
            assert ab.encode()==bb.encode() and ap==bp and af==bf
            assert a.archive(identity)==b.archive(identity)==rows;m["archive_exact"]+=1
            # Full audit of persistent observation-ID mapping, outside timings.
            for i,r in enumerate(rows):
                val,_=b.read(b.id_key(r["id"]));assert val==dict(id=r["id"],sequence=i)
            expected=Basis();expected.append(rows);assert bb.encode()==expected.encode()
            full=core(rows);assert bp==projection(full) and bf==full.conflicts(namespace="main",epoch=CUTOFF)
            x=Explorer(ap,source);y=Explorer(bp,source);x.advance(CAP);y.advance(CAP)
            assert x.packet()==y.packet() and x.frames==y.frames
            y.advance(100000);assert y.packet()["complete"] and y.proofs==reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
            m["exact"]+=1;m["proofs_exact"]+=1;m["conflicted_snapshots"]+=int(bool(bf))
            m["checkpoints"]+=1;m["updates"]+=int(step>0)
    m["whole_wal"]=(a_root/"atomic.bdw4").stat().st_size
    m["sharded_wal"]=(b_root/"atomic.bdw4").stat().st_size
    return m

def main():
    groups=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-sharded-basis-") as tmp:
        for seed in SEEDS:
            for width in WIDTHS:
                for regime in REGIMES:groups[regime].append(case(Path(tmp)/f"{seed}-{width}-{regime}",seed,width,regime))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()};summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==16 and a["updates"]==192
    assert a["checkpoints"]==a["exact"]==a["archive_exact"]==a["proofs_exact"]==a["duplicates"]==208
    assert a["negative_checks"]==64 and a["conflicted_snapshots"]>0
    assert a["sharded_slot_bytes"]<a["whole_basis_bytes"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
