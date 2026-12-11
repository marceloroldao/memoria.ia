"""Zero-LLM deterministic benchmark over real structural trajectory objects."""
import json
import random
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import resource
from dataclasses import asdict
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .indexed_locator import AddressPostings

SIZES=(100,1000,10000)
REPEATS=9
SEED=20261211
SCOPE="postings-scale"

def corpus(n):
    rng=random.Random(SEED)
    index=StructuralTrajectoryIndex()
    for i in range(n):
        # Frequent address 1, ten groups, rare unique address, random suffix.
        addresses=[1,10+i%10,100000+i,rng.randrange(200000,300000)]
        index.ingest_addresses(addresses,hierarchy_id=SCOPE,source_id="fixture",sequence=i,observation_id=f"obs:{i}")
    index.ingest_addresses([1,999999],hierarchy_id="other",source_id="foreign",sequence=0,observation_id="obs:foreign")
    return index

def reference(index,addresses,max_rows=64):
    matches=index.resolve_addresses(addresses,hierarchy_id=SCOPE,limit=max_rows+1)
    if len(matches)>max_rows:
        return {"status":"bounded","matches":[]}
    return {"status":"candidates" if matches else "unresolved","matches":[asdict(m) for m in matches]}

def measure(n):
    index=corpus(n)
    t=perf_counter_ns()
    postings=AddressPostings(index.snapshot(),SCOPE)
    build_ms=(perf_counter_ns()-t)/1e6
    probes={"rare":[100000+n//2],"missing":[999999],"broad":[1],"multi":[100000+n//2,100000+n//3]}
    results=[]
    for label,q in probes.items():
        expected=reference(index,q)
        assert postings.locate(q)==expected
        baseline,optimized=[],[]
        # Alternate ordering to avoid systematic warm-up ordering.
        for i in range(REPEATS):
            for name,func,times in (
                [("scan",lambda:reference(index,q),baseline),("indexed",lambda:postings.locate(q),optimized)]
                if i%2==0 else
                [("indexed",lambda:postings.locate(q),optimized),("scan",lambda:reference(index,q),baseline)]):
                t=perf_counter_ns();value=func();times.append((perf_counter_ns()-t)/1000)
                assert value==expected
        results.append({"probe":label,"status":expected["status"],"matches":len(expected["matches"]),
            "scan_median_us":median(baseline),"indexed_median_us":median(optimized),
            "scan_samples_us":baseline,"indexed_samples_us":optimized})
    return {"n":n,"index_build_ms":build_ms,"unique_addresses":len(postings.postings),
            "posting_memberships":sum(map(len,postings.postings.values())),
            "process_peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"probes":results}

def main():
    report={"protocol":"mcn-postings-v1","seed":SEED,"repeats":REPEATS,"llm_calls":0,"cases":[measure(n) for n in SIZES]}
    path=Path("benchmark-results/mcn-postings.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2)+"\n")
    print("MCN_POSTINGS_RESULT "+json.dumps(report,separators=(",",":")),flush=True)

if __name__=="__main__":
    main()
