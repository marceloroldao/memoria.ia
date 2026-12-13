"""M13.11P: native atomic append-only observation chunks plus compact cursor."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
from bdr.atomic import Operation,DurabilityMode
from .native_checkpoint import StateStore,FORMAT,canonical,digest,CheckpointError
from .native_prefix_stream_gate import (serialize,restore,update,run_id,goal,reject,SEEDS,WIDTHS,REGIMES,STEPS)
from .incremental_prefix_reuse_gate import SubjectProjection,PrefixExplorer,late_batches
from .append_dependency_reuse_gate import batches,CAP,CUTOFF
from .budgeted_route_discovery_gate import fixture
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .budgeted_route_discovery_gate import LIMIT

PROTOCOL="mcn-native-delta-prefix-v1"
DELTA_FORMAT="mcn:prefix-delta:v1"
HEAD=DELTA_FORMAT+":head"

class DeltaStore(StateStore):
    @staticmethod
    def chunk_key(step):return DELTA_FORMAT+":chunk:"+str(step)
    @staticmethod
    def cursor_key(step):return DELTA_FORMAT+":cursor:"+str(step)
    def get_json(self,key):
        raw=self.db.get(key)
        if raw is None:raise CheckpointError("missing delta record")
        obj=json.loads(raw)
        if canonical(obj)!=raw:raise CheckpointError("noncanonical delta record")
        return obj,raw
    def load(self):
        head=self.db.get(HEAD);last=self.db.last_sequence()
        if head is None:
            if last!=0:raise CheckpointError("missing delta head")
            return None
        try:
            meta=json.loads(head)
            if canonical(meta)!=head or set(meta)!={"format","cursor","run_id","chain","cursor_sha"} or meta["format"]!=DELTA_FORMAT:
                raise CheckpointError("invalid delta head")
            step=meta["cursor"]
            if type(step)!=int or not 0<=step<=STEPS or last!=step+1 or self.db.durable_sequence()!=last:
                raise CheckpointError("invalid durable delta sequence")
            cursor,raw=self.get_json(self.cursor_key(step))
            if digest(raw)!=meta["cursor_sha"] or cursor["cursor"]!=step or cursor["run_id"]!=meta["run_id"] or "rows" in cursor:
                raise CheckpointError("cursor identity mismatch")
            rows=[];ids=set();chain=None
            for j in range(step+1):
                part,raw=self.get_json(self.chunk_key(j))
                if set(part)!={"format","step","run_id","start","prev","rows"} or part["format"]!=DELTA_FORMAT or part["step"]!=j or part["run_id"]!=meta["run_id"] or part["start"]!=len(rows) or part["prev"]!=chain:
                    raise CheckpointError("invalid observation chunk chain")
                delta=part["rows"]
                if len(delta)!=(cursor["initial_count"] if j==0 else 2):raise CheckpointError("invalid chunk length")
                for r in delta:
                    if r["id"] in ids:raise CheckpointError("duplicate observation")
                    ids.add(r["id"]);rows.append(r)
                chain=digest(raw)
            if chain!=meta["chain"] or cursor["next_seq"]!=len(rows) or cursor["snapshot_sha"]!=digest(canonical(rows)):
                raise CheckpointError("snapshot reconstruction mismatch")
            return dict(cursor,rows=rows)
        except (ValueError,TypeError,KeyError,IndexError) as exc:
            raise CheckpointError("invalid delta encoding") from exc
    def save(self,state):
        old=self.load();step=state["cursor"];rows=state["rows"]
        if state["format"]!=FORMAT or type(step)!=int or not 0<=step<=STEPS or state["next_seq"]!=len(rows) or state["snapshot_sha"]!=digest(canonical(rows)):
            raise CheckpointError("invalid new snapshot")
        if old is None:
            if step!=0 or len(rows)!=state["initial_count"]:raise CheckpointError("initial chunk required")
            start=0;prev=None
        else:
            if old["run_id"]!=state["run_id"]:raise CheckpointError("run identity mismatch")
            if old["cursor"]==step:
                if old!=state:raise CheckpointError("conflicting duplicate")
                return False
            if step!=old["cursor"]+1:raise CheckpointError("nonconsecutive chunk")
            start=len(old["rows"])
            if rows[:start]!=old["rows"] or len(rows)!=start+2:raise CheckpointError("nonappend mutation")
            prev=json.loads(self.db.get(HEAD))["chain"]
        if len({r["id"] for r in rows})!=len(rows):raise CheckpointError("duplicate observation")
        cursor={k:v for k,v in state.items() if k!="rows"}
        chunk=dict(format=DELTA_FORMAT,step=step,run_id=state["run_id"],start=start,prev=prev,rows=rows[start:])
        craw=canonical(cursor);draw=canonical(chunk)
        head=canonical(dict(format=DELTA_FORMAT,cursor=step,run_id=state["run_id"],chain=digest(draw),cursor_sha=digest(craw)))
        keys=(self.chunk_key(step),self.cursor_key(step),HEAD)
        if any(self.db.get(k) is not None for k in keys[:2]):raise CheckpointError("unexpected existing delta")
        receipt=self.db.write_batch([Operation.put(k,v) for k,v in zip(keys,(draw,craw,head))],durability=DurabilityMode.BATCH_SYNC)
        if not receipt.durable or receipt.operations!=3 or receipt.sequence!=step+1 or self.db.durable_sequence()!=receipt.sequence:
            raise CheckpointError("durable delta ACK required")
        self.written_bytes=len(draw)+len(craw)+len(head)
        self.observation_bytes=len(canonical(rows[start:]))
        return True

def run_case(root,seed,width,regime):
    rows,source,cutoff=fixture(seed,"convergent",width);assert cutoff==CUTOFF
    rows=deepcopy(rows);n=len(rows);identity=run_id(source,rows)
    proj=SubjectProjection(rows);ex=PrefixExplorer(proj.adj,source);ex.advance(CAP)
    fullroot=root/"full";deltaroot=root/"delta"
    m=dict(cases=1,updates=0,checkpoints=0,reopens=0,exact=0,proofs_exact=0,duplicates=0,negative_checks=0,
        full_value_bytes=0,delta_value_bytes=0,full_observation_bytes=0,delta_observation_bytes=0,
        full_save_ns=0,delta_save_ns=0,full_load_ns=0,delta_load_ns=0,rebuild_rows=0,
        full_wal_bytes=0,delta_wal_bytes=0)
    def save(s):
        with StateStore(fullroot) as full,DeltaStore(deltaroot) as delta:
            t=perf_counter_ns();assert full.save(s);m["full_save_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();assert delta.save(s);m["delta_save_ns"]+=perf_counter_ns()-t
            m["full_value_bytes"]+=len(canonical(s))+len(full.db.get(FORMAT+":head"))
            m["delta_value_bytes"]+=delta.written_bytes
            m["full_observation_bytes"]+=len(canonical(s["rows"]));m["delta_observation_bytes"]+=delta.observation_bytes
            assert not full.save(s) and not delta.save(s);m["duplicates"]+=1
            m["checkpoints"]+=1
        with StateStore(fullroot) as full,DeltaStore(deltaroot) as delta:
            t=perf_counter_ns();a=full.load();m["full_load_ns"]+=perf_counter_ns()-t
            t=perf_counter_ns();b=delta.load();m["delta_load_ns"]+=perf_counter_ns()-t
            assert a==b==s;m["exact"]+=1;m["reopens"]+=1
            r,rp,rr=restore(b,source,identity)
            m["rebuild_rows"]+=len(rr)
            assert serialize(r,rr,source,n,s["cursor"])==s
            if s["cursor"]==1:
                bad=deepcopy(s);bad["reads"]+=1
                m["negative_checks"]+=reject(lambda:delta.save(bad))
                bad=deepcopy(s);bad["cursor"]+=2
                m["negative_checks"]+=reject(lambda:delta.save(bad))
                bad=deepcopy(s);bad["cursor"]+=1;bad["rows"][0]["object"]="changed-history"
                bad["rows"]+=deepcopy(rows[-2:]);bad["next_seq"]=len(bad["rows"]);bad["snapshot_sha"]=digest(canonical(bad["rows"]))
                m["negative_checks"]+=reject(lambda:delta.save(bad))
                assert delta.load()==s
            return r,rp,rr
    ex,proj,rows=save(serialize(ex,rows,source,n,0))
    stream=late_batches(seed,rows) if regime=="late" else batches(seed,regime,rows,source)
    for step,(batch,_) in enumerate(stream,1):
        ex,_=update(ex,proj,rows,batch,source)
        ex,proj,rows=save(serialize(ex,rows,source,n,step))
        check=deepcopy(ex);check.advance(100000)
        assert check.packet()["complete"] and check.proofs==reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
        m["updates"]+=1;m["proofs_exact"]+=1
    m["full_wal_bytes"]=(fullroot/"atomic.bdw4").stat().st_size
    m["delta_wal_bytes"]=(deltaroot/"atomic.bdw4").stat().st_size
    return m

def main():
    groups=defaultdict(list)
    with TemporaryDirectory(prefix="mcn-delta-prefix-") as tmp:
        for seed in SEEDS:
            for width in WIDTHS:
                for regime in REGIMES:groups[regime].append(run_case(Path(tmp)/f"{seed}-{width}-{regime}",seed,width,regime))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()}
    summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==16 and a["updates"]==a["proofs_exact"]==192
    assert a["checkpoints"]==a["reopens"]==a["duplicates"]==a["exact"]==208
    assert a["negative_checks"]==48
    assert a["delta_value_bytes"]<a["full_value_bytes"] and a["delta_wal_bytes"]<a["full_wal_bytes"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
