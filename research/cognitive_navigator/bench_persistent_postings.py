"""No-provider benchmark: one BDR payload per corpus, cold reopening, exact parity."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from statistics import median
from .persistent_postings import PersistentPostings
from .bench_postings import corpus,reference,SCOPE,SIZES
from .indexed_locator import AddressPostings
from memoria_resolutiva.bdr_store import native_bdr_available

def ms(t): return (perf_counter_ns()-t)/1e6

def measure(n):
    idx=corpus(n)
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        p=PersistentPostings(root)
        t=perf_counter_ns(); transient=AddressPostings(idx.snapshot(),SCOPE); ram_build=ms(t)
        t=perf_counter_ns(); _,size=p.build(idx,SCOPE); persist=ms(t)
        fresh=PersistentPostings(root)
        t=perf_counter_ns(); loaded=fresh.reopen(idx,SCOPE); reopen=ms(t)
        assert fresh.persistence.last_backend=="bdr"
        probes=[]
        for label,q in [("rare",[100000+n//2]),("absent",[999999]),("broad",[1]),("multi",[100000+n//2,100000+n//3])]:
            expected=reference(idx,q); a=[];b=[]
            for _ in range(9):
                t=perf_counter_ns(); x=transient.locate(q); a.append(ms(t)*1000)
                t=perf_counter_ns(); y=loaded.locate(q); b.append(ms(t)*1000)
                assert x==y==expected
            probes.append({"probe":label,"status":expected["status"],"ram_median_us":median(a),"reopened_median_us":median(b)})
        return {"n":n,"ram_build_ms":ram_build,"persistent_build_ms":persist,"cold_reopen_ms":reopen,
                "serialized_bytes":size,"disk_file_bytes":sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
                "probes":probes,"backend":"bdr"}

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-persistent-postings-v1","provider_calls":0,"cases":[]}
    for n in SIZES:
        c=measure(n);report["cases"].append(c)
        print("MCN_PERSIST_CASE "+json.dumps(c),flush=True)
    p=Path("benchmark-results/mcn-persistent-postings.json")
    p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(report,indent=2)+"\n")
    print("MCN_PERSIST_RESULT "+json.dumps(report,separators=(",",":")),flush=True)

if __name__=="__main__":main()
