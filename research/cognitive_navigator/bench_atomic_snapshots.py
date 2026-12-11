"""Bounded native BDR compact raw + trajectory + postings scale experiment."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .compact_observations import CompactObservationStore
from .atomic_snapshots import AtomicTrajectoryRuntime,AtomicSnapshotPersistence
from .persistent_postings import PersistentPostings,NAMESPACE
from .bench_ingest_session import files,SEED
from .scale_m2 import fixture,ingest,SCOPE
from .m1 import TextNavigator
from .indexed_locator import IndexedTextNavigator

def ms(t): return (perf_counter_ns()-t)/1e6
def digest(b): return hashlib.sha256(b).hexdigest()

def postings(root,index,atomic):
    p=PersistentPostings(root,backend="bdr")
    if atomic: p.persistence=AtomicSnapshotPersistence(root/"payload",namespace=NAMESPACE)
    t=perf_counter_ns();original,size=p.build(index,SCOPE);build=ms(t)
    before=p.pointer.read_bytes()
    fresh=PersistentPostings(root,backend="bdr")
    if atomic: fresh.persistence=AtomicSnapshotPersistence(root/"payload",namespace=NAMESPACE)
    t=perf_counter_ns();loaded=fresh.reopen(index,SCOPE);reopen=ms(t)
    assert fresh.pointer.read_bytes()==before
    assert {a:tuple(sorted(ids)) for a,ids in original.postings.items()}==dict(loaded.postings)
    assert dict(original.rows)==dict(loaded.rows)
    return {"build_ms":build,"reopen_ms":reopen,"payload_bytes":size,**files(root)},loaded

def measure(n):
    texts=fixture(SEED,n)["facts"]
    with TemporaryDirectory() as tmp:
        root=Path(tmp);rawroot=root/"raw"
        t=perf_counter_ns()
        with CompactObservationStore(rawroot,compress=True) as raw:
            ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
            assert raw.last_sequence==raw.durable_sequence==n
        ingest_ms=ms(t);raw_disk=files(rawroot)
        t=perf_counter_ns()
        with CompactObservationStore(rawroot,compress=True) as raw:
            rows=raw.ordered_from(0);raw_read_ms=ms(t)
            assert [r["observation_id"] for r in rows]==ids
            assert [r["provenance"]["source_text"] for r in rows]==texts
            # Reference is actual core occurrence ingestion in RAM, not a new algorithm.
            ref=StructuralTrajectoryIndex();assert ref.sync_observations(raw)==n
            t=perf_counter_ns();rt=AtomicTrajectoryRuntime(raw,root/"traj");build=ms(t)
            before=rt.snapshot_bytes()
            assert rt.index.snapshot()==ref.snapshot() and rt.cursor_count==n
            traj_disk=files(root/"traj")
            t=perf_counter_ns();cold=AtomicTrajectoryRuntime(raw,root/"traj");reopen=ms(t)
            assert cold.replayed_on_open==0 and cold.snapshot_bytes()==before
            post,loaded=postings(root/"postings",cold.index,True)
            a=TextNavigator(ref,hierarchy_id=SCOPE,observations=rows,max_seconds=120)
            b=IndexedTextNavigator(cold.index,hierarchy_id=SCOPE,observations=rows,max_seconds=120)
            # Reopened postings are also tested directly against the core query contract.
            for q in ("antena","registro","inexistente","controlador","minha"):
                x=a.locate_text(q);y=b.locate_text(q)
                assert x==y
                assert loaded.locate([int(v) for v in x["query_addresses"]])=={"status":x["status"],"matches":x["matches"]}
            result={"n":n,"raw":{"ingest_ms":ingest_ms,"reopen_read_ms":raw_read_ms,
                        "payload_bytes":sum(len(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()) for r in rows),**raw_disk},
                    "trajectory":{"build_ms":build,"reopen_ms":reopen,"payload_bytes":len(before),"sha256":digest(before),**traj_disk},
                    "postings":post,"parity":True,"total_allocated_bytes":raw_disk["allocated_file_bytes"]+traj_disk["allocated_file_bytes"]+post["allocated_file_bytes"]}
            # Only bounded 1000 reference checkpoint; do not repeat expensive 10k hierarchy expansion.
            if n==1000:
                t=perf_counter_ns();old=PersistentStructuralTrajectoryRuntimeV2(raw,root/"old-traj",backend="bdr",allow_fallback=False);old_build=ms(t)
                assert old.snapshot_bytes()==before
                old_disk=files(root/"old-traj")
                t=perf_counter_ns();old_cold=PersistentStructuralTrajectoryRuntimeV2(raw,root/"old-traj",backend="bdr",allow_fallback=False);old_reopen=ms(t)
                assert old_cold.replayed_on_open==0 and old_cold.snapshot_bytes()==before
                old_post,old_loaded=postings(root/"old-post",old.index,False)
                assert dict(old_loaded.postings)==dict(loaded.postings)
                result["legacy_derived"]={"trajectory":{"build_ms":old_build,"reopen_ms":old_reopen,**old_disk},"postings":old_post,
                    "total_allocated_bytes":raw_disk["allocated_file_bytes"]+old_disk["allocated_file_bytes"]+old_post["allocated_file_bytes"]}
        return result

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-atomic-snapshots-v1","provider_calls":0,"seed":SEED,"cases":[]}
    for n in (1000,10000):
        c=measure(n);report["cases"].append(c)
        print("MCN_SNAPSHOT_CASE "+json.dumps(c,separators=(",",":")),flush=True)
    p=Path("benchmark-results/mcn-atomic-snapshots.json")
    p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(report,indent=2)+"\n")
    print("MCN_SNAPSHOT_RESULT "+json.dumps(report,separators=(",",":")),flush=True)

if __name__=="__main__":main()
