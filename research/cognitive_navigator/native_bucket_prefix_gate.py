"""M13.19P: native atomic compact basis and exact prefix cursor."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from bdr.atomic import Operation,DurabilityMode
from .native_checkpoint import CheckpointError,canonical,digest
from .native_latest_basis_gate import HEAD,BASIS,PROTOCOL as ARCHIVE_FORMAT,stream,WIDTHS,REGIMES,reject
from .native_bucket_basis_gate import BucketStore,PROTOCOL as BUCKET_FORMAT
from .latest_slot_recovery_gate import Basis,core,projection,STEPS
from .incremental_prefix_reuse_gate import SubjectProjection,PrefixExplorer
from .append_dependency_reuse_gate import CAP,CUTOFF
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-native-bucket-prefix-v1"
CURSOR=PROTOCOL+":cursor"
SEEDS=(141901,141902)
BUCKETS=16

def goal(source):
    return dict(source=source,namespace="main",cutoff=CUTOFF,transit=sorted(TRANSIT),terminal=TERMINAL,limit=LIMIT,cap=CAP)

def encode(ex,identity,step,next_seq,source):
    return dict(format=PROTOCOL,run=identity,step=step,next_seq=next_seq,goal=goal(source),
        inspected=ex.inspected,reads=ex.reads,touched=sorted(ex.touched),
        frames=[[node,list(nodes),list(ids),i] for node,nodes,ids,i in ex.frames],
        proofs=[[end,list(ids)] for end,ids in sorted(ex.proofs)])

def decode(state,basis,identity,step,source):
    proj=SubjectProjection(basis.rows());ex=PrefixExplorer(proj.adj,source)
    fields={"format","run","step","next_seq","goal","inspected","reads","touched","frames","proofs"}
    if set(state)!=fields or state["format"]!=PROTOCOL or state["run"]!=identity or state["step"]!=step or state["next_seq"]!=basis.next_seq or state["goal"]!=goal(source):
        raise CheckpointError("prefix identity mismatch")
    count=state["inspected"];reads=state["reads"]
    if type(count)!=int or not 0<=count<=CAP or type(reads)!=int or reads<count:
        raise CheckpointError("invalid counters")
    byid={e.evidence_id:e for es in proj.adj.values() for e in es}
    def walk(ids,terminal):
        node=source;nodes=[source]
        if len(ids)>LIMIT or terminal and not ids:raise CheckpointError("invalid path length")
        for i,eid in enumerate(ids):
            e=byid.get(eid)
            if e is None or e.subject!=node or e.object in nodes:raise CheckpointError("invalid path continuity")
            if terminal and i==len(ids)-1:
                if e.predicate!=TERMINAL:raise CheckpointError("invalid terminal")
            elif e.predicate not in TRANSIT:raise CheckpointError("invalid transit")
            node=e.object;nodes.append(node)
        return tuple(nodes)
    touched=set(state["touched"])
    if source not in touched or len(touched)>reads:raise CheckpointError("invalid consulted set")
    frames=[]
    for j,(node,nodes,ids,i) in enumerate(state["frames"]):
        nodes=tuple(nodes);ids=tuple(ids)
        if len(ids)!=j or j>=LIMIT or walk(ids,False)!=nodes or node!=nodes[-1] or node not in touched:raise CheckpointError("invalid frame")
        if type(i)!=int or not 0<=i<=len(proj.adj.get(node,())):raise CheckpointError("invalid offset")
        if j:
            parent,_,pids,pi=frames[-1]
            if pi<1 or pids!=ids[:-1] or proj.adj[parent][pi-1].evidence_id!=ids[-1]:raise CheckpointError("invalid ancestry")
        frames.append((node,nodes,ids,i))
    proofs=set()
    for endpoint,ids in state["proofs"]:
        ids=tuple(ids);nodes=walk(ids,True)
        if nodes[-1]!=endpoint or not set(nodes[:-1])<=touched:raise CheckpointError("invalid proof")
        proofs.add((endpoint,ids))
    ex.frames=frames;ex.proofs=proofs;ex.touched=touched;ex.inspected=count;ex.reads=reads
    if encode(ex,identity,step,basis.next_seq,source)!=state:raise CheckpointError("noncanonical cursor")
    return ex

class CursorStore(BucketStore):
    def __init__(self,root):super().__init__(root,BUCKETS)
    def manifest(self,h):
        obj,raw=self.read(BASIS)
        if digest(raw)!=h["basis_sha"] or set(obj)!={"format","size","next_seq","buckets","cursor_sha"} or obj["format"]!=BUCKET_FORMAT or obj["size"]!=self.size or obj["next_seq"]!=h["next_seq"]:
            raise CheckpointError("invalid bound manifest")
        entries={}
        for i,sha in obj["buckets"]:
            if type(i)!=int or not 0<=i<self.size or i in entries:raise CheckpointError("invalid bucket ID")
            entries[i]=sha
        if obj["buckets"]!=[[i,sha] for i,sha in sorted(entries.items())]:raise CheckpointError("invalid manifest order")
        return entries
    def recover(self,identity,source):
        h=self.meta()
        if h is None:return None
        basis=self.fast(identity)
        manifest,_=self.read(BASIS)
        state,raw=self.read(CURSOR)
        if digest(raw)!=manifest["cursor_sha"]:raise CheckpointError("cursor digest mismatch")
        return basis,decode(state,basis,identity,h["step"],source)
    def plan(self,identity,step,delta,source):
        prior=self.recover(identity,source)
        if prior is None:
            basis=Basis();basis.append(delta)
            ex=PrefixExplorer(SubjectProjection(basis.rows()).adj,source);ex.advance(CAP)
            restarted=True
        else:
            basis,ex=prior;basis.append(delta)
            adj=SubjectProjection(basis.rows()).adj
            restarted=any(ex.adj.get(s,())!=adj.get(s,()) for s in ex.touched)
            if restarted:
                ex=PrefixExplorer(adj,source);ex.advance(CAP)
            else:ex.adj=adj
        self.plan_rows=len(basis.rows())
        return encode(ex,identity,step,basis.next_seq,source),restarted,ex.inspected if restarted else 0
    def append(self,identity,step,delta,source):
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
        cursor,restarted,inspections=self.plan(identity,step,delta,source)
        craw=canonical(cursor)
        manifest=canonical(dict(format=BUCKET_FORMAT,size=self.size,next_seq=start+len(delta),buckets=[[i,sha] for i,sha in sorted(entries.items())],cursor_sha=digest(craw)))
        draw=canonical(dict(format=ARCHIVE_FORMAT,run=identity,step=step,start=start,prev=prev,rows=delta))
        head=canonical(dict(format=ARCHIVE_FORMAT,run=identity,step=step,next_seq=start+len(delta),chain=digest(draw),basis_sha=digest(manifest)))
        ck=self.chunk_key(step)
        if self.db.get(ck) is not None:raise CheckpointError("existing chunk")
        writes.update({ck:draw,BASIS:manifest,HEAD:head,CURSOR:craw})
        receipt=self.db.write_batch([Operation.put(k,v) for k,v in writes.items()],durability=DurabilityMode.BATCH_SYNC)
        if not receipt.durable or receipt.operations!=len(writes) or receipt.sequence!=step+1 or self.db.durable_sequence()!=step+1:raise CheckpointError("invalid durable ACK")
        self.value_bytes=sum(map(len,writes.values()));self.key_bytes=sum(len(k.encode()) for k in writes)
        self.operations=len(writes);self.manifest_bytes=len(manifest)
        self.cursor_bytes=len(craw);self.restarted=restarted;self.forward=inspections
        return True


def case(root,seed,width,regime):
    source,chunks=stream(seed,width,regime)
    identity=digest(canonical(dict(protocol=PROTOCOL,goal=goal(source),initial=chunks[0])))
    rows=[]
    m=defaultdict(int)
    for step,delta in enumerate(chunks):
        with CursorStore(root) as store:
            t=perf_counter_ns();assert store.append(identity,step,delta,source);m["save_ns"]+=perf_counter_ns()-t
            m["cursor_bytes"]+=store.cursor_bytes;m["values"]+=store.value_bytes;m["keys"]+=store.key_bytes
            m["operations"]+=store.operations;m["plan_rows"]+=store.plan_rows
            m["forward"]+=store.forward
            if step:m["restarted"]+=int(store.restarted);m["reused"]+=int(not store.restarted)
            assert not store.append(identity,step,delta,source);m["duplicates"]+=1
            if step==1:
                m["negative_checks"]+=reject(lambda:store.recover("wrong-run",source))
                m["negative_checks"]+=reject(lambda:store.recover(identity,"wrong-source"))
                m["negative_checks"]+=reject(lambda:store.append(identity,step+2,delta,source))
                bad=deepcopy(delta);bad[0]["object"]="conflicting"
                m["negative_checks"]+=reject(lambda:store.append(identity,step,bad,source))
                m["negative_checks"]+=reject(lambda:store.append(identity,step+1,delta,source))
        rows.extend(deepcopy(delta))
        with CursorStore(root) as store:
            t=perf_counter_ns();basis,ex=store.recover(identity,source);m["recover_ns"]+=perf_counter_ns()-t
            m["recover_rows"]+=len(basis.rows())
            assert store.archive(identity)==rows;m["archive_exact"]+=1
            for i,r in enumerate(rows):
                value,_=store.read(store.id_key(r["id"]));assert value==dict(id=r["id"],sequence=i)
            full=core(rows);active=projection(full)
            compact=core(basis.rows());assert projection(compact)==active
            assert compact.conflicts(namespace="main",epoch=CUTOFF)==full.conflicts(namespace="main",epoch=CUTOFF)
            expected=Basis();expected.append(rows);assert basis.encode()==expected.encode()
            # Independent full restart from full archive, not the saved cursor.
            baseline=Explorer(active,source);baseline.advance(CAP)
            assert ex.packet()==baseline.packet() and ex.frames==baseline.frames
            check=PrefixExplorer(SubjectProjection(rows).adj,source);check.advance(CAP)
            assert encode(ex,identity,step,len(rows),source)==encode(check,identity,step,len(rows),source)
            m["baseline_forward"]+=baseline.inspected
            audit=deepcopy(ex);audit.advance(100000)
            assert audit.packet()["complete"] and audit.proofs==reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
            m["exact"]+=1;m["proofs_exact"]+=1;m["checkpoints"]+=1;m["updates"]+=int(step>0)
            m["full_rows"]+=len(rows);m["partial"]+=int(bool(ex.frames))
    m["cases"]=1;m["wal"]=(root/"atomic.bdw4").stat().st_size
    return dict(m)

def main():
    groups=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-bucket-prefix-") as tmp:
        for seed in SEEDS:
            for width in WIDTHS:
                for regime in REGIMES:groups[regime].append(case(Path(tmp)/f"{seed}-{width}-{regime}",seed,width,regime))
    def summarize(rs):
        total=defaultdict(int)
        for r in rs:
            for k,v in r.items():total[k]+=v
        return dict(total)
    summary={k:summarize(v) for k,v in groups.items()};summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==16 and a["updates"]==192
    assert a["checkpoints"]==a["exact"]==a["archive_exact"]==a["proofs_exact"]==a["duplicates"]==208
    assert a["negative_checks"]==80 and a["reused"]+a["restarted"]==192 and a["reused"]>0
    assert a["recover_rows"]<a["full_rows"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
