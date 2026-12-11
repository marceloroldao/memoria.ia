"""No-provider benchmark, paired corpora, same per-record durable commits and index fsync."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from .scale_m2 import fixture,ingest
from .ingest_session import measured_store

SIZES=(30,100,200)
SEED=20261211

def files(root):
    entries=[p.stat() for p in root.rglob("*") if p.is_file()]
    return {"logical_file_bytes":sum(s.st_size for s in entries),"allocated_file_bytes":sum(s.st_blocks*512 for s in entries)}

def measure(root,texts,reuse):
    raw=measured_store(root,reuse=reuse)
    actual_fsync=os.fsync
    fsync_ns=0
    count=0
    def measured_fsync(fd):
        nonlocal fsync_ns,count
        t=perf_counter_ns()
        try: return actual_fsync(fd)
        finally:
            fsync_ns+=perf_counter_ns()-t;count+=1
    t=perf_counter_ns()
    # Python os.fsync only; native durability is contained in add_durable/close.
    with patch("memoria_resolutiva.structural_observation.os.fsync",side_effect=measured_fsync):
        with raw.persistence.session():
            ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
    elapsed=(perf_counter_ns()-t)/1e6
    assert count==len(texts)
    metrics=raw.persistence.metrics()
    expected_opens=1 if reuse else len(texts)
    assert metrics["counts"]["open"]==expected_opens
    assert metrics["counts"]["close"]==expected_opens
    assert metrics["counts"]["add_durable"]==len(texts)
    disk=files(root)
    t=perf_counter_ns()
    cold=StructuralObservationStore(root,backend="bdr",allow_fallback=False)
    rows=cold.ordered_from(0)
    reopen=(perf_counter_ns()-t)/1e6
    assert cold.backend=="bdr" and [r["observation_id"] for r in rows]==ids
    assert [r["provenance"]["source_text"] for r in rows]==texts
    before=cold.index_path.read_bytes()
    for i in (0,len(texts)//2,len(texts)-1):
        assert ingest(cold,texts[i],i)==ids[i]
    assert cold.count==len(texts) and cold.index_path.read_bytes()==before
    # Use canonical envelope digest and index bytes to compare the two implementations.
    digest=hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    index_digest=hashlib.sha256(before).hexdigest()
    result={"elapsed_ms":elapsed,"reopen_ms":reopen,"python_index_fsync_ms":fsync_ns/1e6,
            "python_index_fsync_count":count,"payload_bytes":sum(len(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()) for r in rows),
            "envelope_digest":digest,"index_digest":index_digest,**disk,**metrics}
    # Does the unchanged production trajectory runtime accept these receipts?
    runtime=PersistentStructuralTrajectoryRuntimeV2(cold,root.parent/(root.name+"-traj"),backend="bdr",allow_fallback=False)
    assert runtime.status()["backend"]=="bdr" and runtime.index.count==len(texts)
    result["trajectory_digest"]=hashlib.sha256(runtime.snapshot_bytes()).hexdigest()
    return result

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-bdr-session-v1","seed":SEED,"provider_calls":0,"cases":[]}
    for n in SIZES:
        texts=fixture(SEED,n)["facts"]
        with TemporaryDirectory() as tmp:
            root=Path(tmp); results={}
            for mode in (("reused","per_record") if n==100 else ("per_record","reused")):
                results[mode]=measure(root/mode,texts,mode=="reused")
            a,b=results["per_record"],results["reused"]
            for key in ("envelope_digest","index_digest","trajectory_digest"):
                assert a[key]==b[key]
            c={"n":n,**results,"exact_parity":True,"speedup":a["elapsed_ms"]/b["elapsed_ms"]}
            report["cases"].append(c)
            print("MCN_SESSION_CASE "+json.dumps(c,separators=(",",":")),flush=True)
    path=Path("benchmark-results/mcn-bdr-session.json")
    path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report,indent=2)+"\n")
    print("MCN_SESSION_RESULT "+json.dumps(report,separators=(",",":")),flush=True)

if __name__=="__main__":main()
