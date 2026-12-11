"""Paired native BDR at 1000 records, no provider calls, separate new format."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from .bench_ingest_session import measure,files,SEED
from .scale_m2 import fixture,ingest
from .compact_observations import CompactObservationStore,encode

def ms(t): return (perf_counter_ns()-t)/1e6
def compact(root,texts,compress):
    t=perf_counter_ns()
    with CompactObservationStore(root,compress=compress) as raw:
        ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
        assert raw.last_sequence==raw.durable_sequence
        seq=raw.durable_sequence
    elapsed=ms(t)
    disk=files(root)
    t=perf_counter_ns()
    with CompactObservationStore(root,compress=compress) as cold:
        rows=cold.ordered_from(0)
        reopen=ms(t)
        assert [r["observation_id"] for r in rows]==ids
        assert [r["provenance"]["source_text"] for r in rows]==texts
        before=cold.last_sequence
        for i in (0,len(texts)//2,len(texts)-1):
            assert ingest(cold,texts[i],i)==ids[i]
        assert cold.count==len(texts) and cold.last_sequence==before
        payloads=[json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode() for r in rows]
        digest=hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        runtime=PersistentStructuralTrajectoryRuntimeV2(cold,root.parent/(root.name+"-traj"),backend="bdr",allow_fallback=False)
        assert runtime.index.count==len(texts)
        trajectory_digest=hashlib.sha256(runtime.snapshot_bytes()).hexdigest()
        # Reopen unchanged trajectory runtime from checkpoint with same logical raw API.
        runtime=PersistentStructuralTrajectoryRuntimeV2(cold,root.parent/(root.name+"-traj"),backend="bdr",allow_fallback=False)
        assert runtime.replayed_on_open==0 and hashlib.sha256(runtime.snapshot_bytes()).hexdigest()==trajectory_digest
    return {"elapsed_ms":elapsed,"reopen_ms":reopen,"envelope_digest":digest,
            "trajectory_digest":trajectory_digest,"payload_bytes":sum(map(len,payloads)),
            "encoded_frame_bytes":sum(len(encode(p,compress)) for p in payloads),
            "durable_sequence":seq,**disk}

def main():
    assert native_bdr_available()
    texts=fixture(SEED,1000)["facts"]
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        report={"protocol":"mcn-compact-raw-v1","n":len(texts),"seed":SEED,"provider_calls":0}
        report["hierarchical_reused"]=measure(root/"hierarchical",texts,True)
        print("MCN_COMPACT_CONTROL "+json.dumps(report["hierarchical_reused"]),flush=True)
        for label,compress in (("atomic_plain",False),("atomic_zlib",True)):
            report[label]=compact(root/label,texts,compress)
            assert report[label]["envelope_digest"]==report["hierarchical_reused"]["envelope_digest"]
            assert report[label]["trajectory_digest"]==report["hierarchical_reused"]["trajectory_digest"]
            print("MCN_COMPACT_CASE "+json.dumps({"mode":label,**report[label]}),flush=True)
        report["exact_parity"]=True
    path=Path("benchmark-results/mcn-compact-raw.json")
    path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report,indent=2)+"\n")
    print("MCN_COMPACT_RESULT "+json.dumps(report,separators=(",",":")),flush=True)

if __name__=="__main__":main()
