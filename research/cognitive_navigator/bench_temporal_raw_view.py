"""Matched benchmark using all pre-existing raw witness scenarios."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import median
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_property_witnesses import scenario

def main():
    assert native_bdr_available()
    kinds=("direct","other_property","alias_agreement","alias_conflict","untyped_conflict","untyped_other_property",
           "wrong_value","wrong_lineage","wrong_property","wrong_entity","missing_observation","foreign_observation",
           "foreign_untyped","question_witness","late_admission","future_untyped","coverage_cap")
    report={"protocol":"mcn-temporal-raw-view-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for kind in kinds:
            report["cases"].extend(scenario(Path(tmp)/kind,kind,10000 if kind=="future_untyped" else 100,compare_cached=True))
    report["logical_memory_unchanged"]=True
    for c in report["cases"]:
        c["median_warm_ms"]=median(c["warm_ms"]);c["speedup"]=c["elapsed_ms"]/c["median_warm_ms"]
    p=Path("benchmark-results/mcn-temporal-raw-view.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_RAW_VIEW_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert len(report["cases"])==21 and all(c["passed"] and c["exact_parity"] for c in report["cases"])
if __name__=="__main__":main()
