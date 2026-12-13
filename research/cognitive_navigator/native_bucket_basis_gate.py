"""M13.16P: matched whole, per-slot and deterministic bucket materialization."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from bdr.atomic import Operation,DurabilityMode
from .native_checkpoint import CheckpointError,canonical,digest
from .native_latest_basis_gate import BasisStore,HEAD,BASIS,PROTOCOL as ARCHIVE_FORMAT,stream,SEEDS,WIDTHS,REGIMES,reject
from .native_sharded_basis_gate import ShardedStore
from .latest_slot_recovery_gate import Basis,core,projection,STEPS
from .append_dependency_reuse_gate import CAP,CUTOFF
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-native-bucket-basis-v1"
SIZES=(4,16,64)
ARMS=("whole","slot")+tuple("bucket"+str(n) for n in SIZES)

class BucketStore(BasisStore):
    def __init__(self,root,size):
        assert size in SIZES
        self.size=size
        super().__init__(root)
    def bucket(self,s,p):return int(digest(canonical([s,p])),16)%self.size
    def bucket_key(self,i):return PROTOCOL+":bucket:"+str(i)
    def id_key(self,eid):return PROTOCOL+":id:"+digest(canonical(eid))
    def manifest(self,h):
        obj,raw=self.read(BASIS)
        if digest(raw)!=h["basis_sha"] or set(obj)!={"format","size","next_seq","buckets"} or obj["format"]!=PROTOCOL or obj["size"]!=self.size or obj["next_seq"]!=h["next_seq"]:
            raise CheckpointError("invalid bucket manifest")
        entries={}
        for i,sha in obj["buckets"]:
            if type(i)!=int or not 0<=i<self.size or i in entries:raise CheckpointError("invalid bucket ID")
            entries[i]=sha
        if obj["buckets"]!=[[i,sha] for i,sha in sorted(entries.items())]:raise CheckpointError("invalid manifest order")
        return entries
    def load_bucket(self,i,sha,next_seq):
        obj,raw=self.read(self.bucket_key(i))
        if digest(raw)!=sha or set(obj)!={"bucket","slots"} or obj["bucket"]!=i or not obj["slots"]:
            raise CheckpointError("invalid bucket")
        if any(self.bucket(s,p)!=i for s,p,_,_ in obj["slots"]):raise CheckpointError("misplaced slot")
        try:b=Basis.decode(dict(next_seq=next_seq,slots=obj["slots"]))
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:raise CheckpointError("invalid bucket basis") from e
        return b
    def fast(self,identity):
        h=self.meta()
        if h is None:return None
        if h["run"]!=identity:raise CheckpointError("run mismatch")
        entries=self.manifest(h);slots=[]
        for i,sha in sorted(entries.items()):slots.extend(self.load_bucket(i,sha,h["next_seq"]).encode()["slots"])
        slots.sort(key=lambda x:(x[0],x[1]))
        self.recovery_bucket_reads=len(entries)
        try:return Basis.decode(dict(next_seq=h["next_seq"],slots=slots))
        except (AssertionError,ValueError,TypeError,KeyError,IndexError) as e:raise CheckpointError("invalid combined basis") from e
    def append(self,identity,step,delta):
        h=self.meta()
        if type(step)!=int or not 0<=step<=STEPS or not delta:raise CheckpointError("invalid append")
        if h is None:
            if step!=0:raise CheckpointError("initial chunk required")
            entries={};start=0;prev=None
        else:
            if h["run"]!=identity:raise CheckpointError("run mismatch")
            if step==h["step"]:
                c,_=self.read(self.chunk_key(step))
                if c["rows"]!=delta:raise CheckpointError("conflicting duplicate")
                return False
            if step!=h["step"]+1 or len(delta)!=2:raise CheckpointError("invalid ordinal")
            entries=self.manifest(h);start=h["next_seq"];prev=h["chain"]
        writes={};pending={};self.bucket_reads=0;self.bucket_input_rows=0
        for seq,r in enumerate(delta,start):
            k=self.id_key(r["id"])
            if k in writes or self.db.get(k) is not None:raise CheckpointError("duplicate evidence or hash collision")
            writes[k]=canonical(dict(id=r["id"],sequence=seq))
            if r["namespace"]!="main" or r["epoch"]>CUTOFF:continue
            slot=(r["subject"],r["predicate"]);i=self.bucket(*slot)
            if i not in pending:
                if i in entries:
                    b=self.load_bucket(i,entries[i],start);self.bucket_reads+=1;self.bucket_input_rows+=len(b.rows())
                else:b=Basis()
                pending[i]=b
            b=pending[i]
            # Global sequence, not bucket-local sequence. Basis.append advances
            # from the supplied archival ordinal and preserves all latest rows.
            b.next_seq=seq;b.append([r])
        self.id_bytes=sum(map(len,writes.values()));self.id_lookups=len(delta)
        self.bucket_bytes=0;self.bucket_writes=0
        for i,b in sorted(pending.items()):
            raw=canonical(dict(bucket=i,slots=b.encode()["slots"]));sha=digest(raw)
            if entries.get(i)==sha:continue
            k=self.bucket_key(i)
            if i not in entries and self.db.get(k) is not None:raise CheckpointError("existing unlisted bucket")
            entries[i]=sha;writes[k]=raw
            self.bucket_bytes+=len(raw);self.bucket_writes+=1
        manifest=canonical(dict(format=PROTOCOL,size=self.size,next_seq=start+len(delta),buckets=[[i,sha] for i,sha in sorted(entries.items())]))
        draw=canonical(dict(format=ARCHIVE_FORMAT,run=identity,step=step,start=start,prev=prev,rows=delta))
        head=canonical(dict(format=ARCHIVE_FORMAT,run=identity,step=step,next_seq=start+len(delta),chain=digest(draw),basis_sha=digest(manifest)))
        ck=self.chunk_key(step)
        if self.db.get(ck) is not None:raise CheckpointError("existing chunk")
        writes.update({ck:draw,BASIS:manifest,HEAD:head})
        receipt=self.db.write_batch([Operation.put(k,v) for k,v in writes.items()],durability=DurabilityMode.BATCH_SYNC)
        if not receipt.durable or receipt.operations!=len(writes) or receipt.sequence!=step+1 or self.db.durable_sequence()!=step+1:raise CheckpointError("invalid durable ACK")
        self.value_bytes=sum(map(len,writes.values()));self.key_bytes=sum(len(k.encode()) for k in writes)
        self.operations=len(writes);self.manifest_bytes=len(manifest)
        return True

def open_arm(root,arm):
    if arm=="whole":return BasisStore(root/arm)
    if arm=="slot":return ShardedStore(root/arm)
    return BucketStore(root/arm,int(arm[6:]))

def case(root,seed,width,regime):
    source,chunks=stream(seed,width,regime)
    identity=digest(canonical(dict(protocol=PROTOCOL,source=source,cutoff=CUTOFF,initial=chunks[0])))
    rows=[]
    metrics={a:defaultdict(int) for a in ARMS}
    for step,delta in enumerate(chunks):
        rows.extend(deepcopy(delta))
        full=core(rows);fa=projection(full);fc=full.conflicts(namespace="main",epoch=CUTOFF)
        expected=Basis();expected.append(rows)
        baseline=Explorer(fa,source);baseline.advance(CAP)
        ref=reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
        for arm in ARMS:
            m=metrics[arm]
            with open_arm(root,arm) as s:
                t=perf_counter_ns();assert s.append(identity,step,delta);m["save_ns"]+=perf_counter_ns()-t
                if arm=="whole":
                    m["values"]+=s.archive_bytes+s.basis_bytes+s.head_bytes
                    m["keys"]+=sum(len(k.encode()) for k in (s.chunk_key(step),BASIS,HEAD))
                    m["operations"]+=3;m["materialized_bytes"]+=s.basis_bytes
                    m["archive_validation_rows"]+=s.validation_rows
                else:
                    m["values"]+=s.value_bytes;m["keys"]+=s.key_bytes;m["operations"]+=s.operations
                    m["manifest_bytes"]+=s.manifest_bytes;m["id_bytes"]+=s.id_bytes;m["id_lookups"]+=s.id_lookups
                    if arm=="slot":
                        m["materialized_bytes"]+=s.slot_bytes;m["materialization_reads"]+=s.slot_reads;m["materialization_writes"]+=s.slot_writes
                    else:
                        m["materialized_bytes"]+=s.bucket_bytes;m["materialization_reads"]+=s.bucket_reads;m["materialization_writes"]+=s.bucket_writes
                        m["bucket_input_rows"]+=s.bucket_input_rows
                assert not s.append(identity,step,delta);m["duplicates"]+=1
                if step==1:
                    m["negative_checks"]+=reject(lambda:s.fast("wrong-run"))
                    m["negative_checks"]+=reject(lambda:s.append(identity,step+2,delta))
                    bad=deepcopy(delta);bad[0]["object"]="conflicting"
                    m["negative_checks"]+=reject(lambda:s.append(identity,step,bad))
                    m["negative_checks"]+=reject(lambda:s.append(identity,step+1,delta))
            with open_arm(root,arm) as s:
                t=perf_counter_ns();b=s.fast(identity);c=core(b.rows());ap=projection(c);cf=c.conflicts(namespace="main",epoch=CUTOFF);m["recovery_ns"]+=perf_counter_ns()-t
                m["recovery_materialization_reads"]+=1 if arm=="whole" else len(b.slots) if arm=="slot" else s.recovery_bucket_reads
                assert b.encode()==expected.encode() and ap==fa and cf==fc
                assert s.archive(identity)==rows;m["archive_exact"]+=1
                if arm!="whole":
                    for i,r in enumerate(rows):
                        v,_=s.read(s.id_key(r["id"]));assert v==dict(id=r["id"],sequence=i)
                ex=Explorer(ap,source);ex.advance(CAP);assert ex.packet()==baseline.packet() and ex.frames==baseline.frames
                ex.advance(100000);assert ex.packet()["complete"] and ex.proofs==ref
                m["exact"]+=1;m["proofs_exact"]+=1;m["checkpoints"]+=1;m["updates"]+=int(step>0)
                m["conflicted_snapshots"]+=int(bool(cf))
    for arm,m in metrics.items():
        m["cases"]=1;m["wal"]=(root/arm/"atomic.bdw4").stat().st_size
    return metrics

def main():
    groups=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-bucket-basis-") as tmp:
        for seed in SEEDS:
            for width in WIDTHS:
                for regime in REGIMES:groups[regime].append(case(Path(tmp)/f"{seed}-{width}-{regime}",seed,width,regime))
    def summarize(rs):
        out={}
        for arm in ARMS:
            total=defaultdict(int)
            for r in rs:
                for k,v in r[arm].items():total[k]+=v
            out[arm]=dict(total)
        return out
    summary={k:summarize(v) for k,v in groups.items()};summary["all"]=summarize([x for v in groups.values() for x in v])
    for a in summary["all"].values():
        assert a["cases"]==16 and a["updates"]==192
        assert a["checkpoints"]==a["exact"]==a["archive_exact"]==a["proofs_exact"]==a["duplicates"]==208
        assert a["negative_checks"]==64 and a["conflicted_snapshots"]>0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
