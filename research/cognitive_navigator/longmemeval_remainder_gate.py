"""M11.1: frozen LongMemEval retrieval on the remaining non-abstention split."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from random import Random
from .longmemeval_retrieval_gate import REV,TYPES,OUTPUTS,choose,evaluate

SHA256="d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
PROTOCOL="mcn-longmemeval-frozen-remainder-v1"

def hash_id(row):
    return hashlib.sha256(row["question_id"].encode()).hexdigest()

def partition(data):
    pilot={hash_id(r) for r in choose(data)}
    assert len(pilot)==24
    eligible=[r for r in data if not r["question_id"].endswith("_abs")]
    assert all(r["question_type"] in TYPES for r in eligible)
    remain=[r for r in eligible if hash_id(r) not in pilot]
    assert len(remain)+len(pilot)==len(eligible)
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,source_count=len(data),
                  excluded_abstention=len(data)-len(eligible),pilot=sorted(pilot),
                  expected={typ:sorted(hash_id(r) for r in remain if r["question_type"]==typ) for typ in TYPES},
                  provider_calls=0)
    return manifest,remain

def validate(row):
    assert row["logical_memory_unchanged"]
    assert row["question_type"] in TYPES and set(row["arms"])==set(OUTPUTS)
    for a in row["arms"].values():
        assert 0<=a["documents"]<=12
        for key in ("turn","session"):
            assert a[key+"_total"]==row["pool"][key+"_total"]
            assert 0<=a[key+"_hit"]<=a[key+"_total"]
            assert a[key+"_complete"]==int(bool(a[key+"_total"]) and a[key+"_hit"]==a[key+"_total"])

def run(source,out,typ):
    assert typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    manifest,remain=partition(json.loads(source.read_bytes()))
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    selected=sorted((r for r in remain if r["question_type"]==typ),key=hash_id)
    print(json.dumps({"type":typ,"planned":len(selected),"excluded_pilot":24,"excluded_abstention":manifest["excluded_abstention"]}),flush=True)
    for i,entry in enumerate(selected):
        result=evaluate(entry);validate(result)
        assert result["id_hash"]==hash_id(entry)
        (out/f"case-{i:03d}.json").write_text(json.dumps(result,sort_keys=True))
        if (i+1)%10==0 or i+1==len(selected):
            print(json.dumps({"type":typ,"completed":i+1,"planned":len(selected)}),flush=True)

def summarize(rows):
    return {"queries":len(rows),
            "labeled_turn_queries":sum(r["pool"]["turn_total"]>0 for r in rows),
            "labeled_session_queries":sum(r["pool"]["session_total"]>0 for r in rows),
            "records":sum(r["records"] for r in rows),"sessions":sum(r["sessions"] for r in rows),
            "init_ns":sum(r["init_ns"] for r in rows),
            "pool":{k:sum(r["pool"][k] for r in rows) for k in rows[0]["pool"]},
            "arms":{a:{k:sum(r["arms"][a][k] for r in rows) for k in rows[0]["arms"][a]} for a in OUTPUTS}}

def paired(rows):
    # Resample paired questions within official types; descriptive, not a
    # confidence guarantee for independent real users or deployment.
    groups=[[r for r in rows if r["question_type"]==typ] for typ in TYPES]
    rng=Random(11012026);samples={a:{k:[] for k in ("turn_recall","turn_complete","session_complete")} for a in OUTPUTS if a!="bm25"}
    for _ in range(1000):
        sample=[rng.choice(g) for g in groups for _ in g]
        for a,metrics in samples.items():
            for metric,den_key,num_key in (("turn_recall","turn_total","turn_hit"),("turn_complete","turn_total","turn_complete"),("session_complete","session_total","session_complete")):
                eligible=[r for r in sample if r["pool"][den_key]>0]
                denominator=sum(r["pool"][den_key] for r in eligible) if metric=="turn_recall" else len(eligible)
                if denominator:
                    metrics[metric].append(sum(r["arms"][a][num_key]-r["arms"]["bm25"][num_key] for r in eligible)/denominator)
    return {a:{k:[sorted(v)[int(.025*(len(v)-1))],sorted(v)[int(.975*(len(v)-1))]] if v else None for k,v in metrics.items()} for a,metrics in samples.items()}

def aggregate(root,out):
    paths=sorted(root.glob("*/manifest.json"))
    assert len(paths)==len(TYPES)
    manifests=[json.loads(p.read_text()) for p in paths]
    manifest=manifests[0];assert all(m==manifest for m in manifests)
    assert manifest["protocol"]==PROTOCOL and manifest["revision"]==REV and manifest["sha256"]==SHA256
    assert set(manifest["expected"])==set(TYPES) and len(manifest["pilot"])==24
    expected=[i for typ in TYPES for i in manifest["expected"][typ]]
    assert len(expected)==len(set(expected)) and not set(expected)&set(manifest["pilot"])
    assert len(expected)+24+manifest["excluded_abstention"]==manifest["source_count"]==500
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==len(expected) and sorted(r["id_hash"] for r in rows)==sorted(expected)
    for r in rows:
        validate(r);assert r["id_hash"] in manifest["expected"][r["question_type"]]
    assert Counter(r["question_type"] for r in rows)=={typ:len(manifest["expected"][typ]) for typ in TYPES}
    payload=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,provider_calls=0,
                 excluded_pilot=24,excluded_abstention=manifest["excluded_abstention"],
                 summary={"all":summarize(rows),**{typ:summarize([r for r in rows if r["question_type"]==typ]) for typ in TYPES}},
                 paired_descriptive_intervals=paired(rows))
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
