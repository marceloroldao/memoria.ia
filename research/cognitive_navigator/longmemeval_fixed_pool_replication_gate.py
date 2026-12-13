"""M12.5: frozen fixed-pool selection replication on disjoint semantic IDs."""
import hashlib,json,sys
from pathlib import Path
from random import Random
import torch
from .longmemeval_fixed_pool_gate import evaluate,summarize,Cross,Encoder,ARMS,K,POOL,MODEL,MODEL_REV,RERANKER,RERANKER_REV
from .longmemeval_goal_capacity_gate import sample as goal_sample
from .longmemeval_shortlist_gate import split,id_hash
from .longmemeval_remainder_gate import SHA256
from .longmemeval_retrieval_gate import REV,TYPES

PROTOCOL="mcn-fixed-pool-selection-replication-v1"
PER_TYPE=8

def sample(data):
    previous={id_hash(r) for group in split(data).values() for r in group}
    previous.update(id_hash(r) for r in goal_sample(data))
    assert len(previous)==72
    chosen=[]
    for t in TYPES:
        eligible=[r for r in data if r["question_type"]==t and not r["question_id"].endswith("_abs") and id_hash(r) not in previous]
        eligible.sort(key=lambda r:hashlib.sha256(("mcn-m12.5:"+r["question_id"]).encode()).hexdigest())
        assert len(eligible)>=PER_TYPE
        chosen.extend(eligible[:PER_TYPE])
    ids={id_hash(r) for r in chosen}
    assert len(ids)==48 and not ids&previous
    return chosen,sorted(previous)

def run(source,out,typ):
    assert typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    entries,previous=sample(json.loads(source.read_bytes()))
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,encoder=MODEL,encoder_revision=MODEL_REV,
        reranker=RERANKER,reranker_revision=RERANKER_REV,provider_calls=0,
        excluded=previous,ids={t:sorted(id_hash(r) for r in entries if r["question_type"]==t) for t in TYPES})
    out.mkdir(parents=True,exist_ok=True);(out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder();cross=Cross()
    selected=[r for r in entries if r["question_type"]==typ];assert len(selected)==PER_TYPE
    for i,entry in enumerate(selected):
        r=evaluate(entry,encoder,cross)
        (out/f"case-{i:02d}.json").write_text(json.dumps(r,sort_keys=True))
        print(json.dumps(dict(case=i,type=typ,pool=r["pool"]["turn_hit"],gold=r["pool"]["turn_total"],hits={a:v["turn_hit"] for a,v in r["arms"].items()}),sort_keys=True),flush=True)

def intervals(rows):
    # Paired bootstrap of balanced sample within question type, descriptive.
    groups=[[r for r in rows if r["question_type"]==t] for t in TYPES]
    contrasts=(("cross","dense"),("dense_address","dense"),("cross_address","cross"),("dense_session","dense"),("cross_session","cross"))
    metrics=("turn_hit","turn_complete","session_hit","session_complete")
    def delta(rs,a,b,m):
        den=sum(r["pool"]["turn_total" if m=="turn_hit" else "session_total"] for r in rs) if m.endswith("_hit") else len(rs)
        return sum(r["arms"][a][m]-r["arms"][b][m] for r in rs)/den
    rng=Random(1252026)
    values={(a,b,m):[] for a,b in contrasts for m in metrics}
    for _ in range(2000):
        rs=[rng.choice(g) for g in groups for _ in g]
        for (a,b,m),v in values.items():v.append(delta(rs,a,b,m))
    out={}
    for (a,b,m),v in values.items():
        v.sort();out.setdefault(a+"_minus_"+b,{})[m]={"delta":delta(rows,a,b,m),"interval_95_descriptive":[v[49],v[1949]]}
    return out

def decomposition(rows):
    # Count separate failure modes; missing-from-pool cannot be fixed by reranking.
    total=sum(r["pool"]["turn_total"] for r in rows);in_pool=sum(r["pool"]["turn_hit"] for r in rows)
    return dict(total=total,in_pool=in_pool,missing_from_pool=total-in_pool,
        selection_misses={a:in_pool-sum(r["arms"][a]["turn_hit"] for r in rows) for a in ARMS},
        complete_pool_cases=sum(r["pool"]["turn_complete"] for r in rows),
        complete_output_cases={a:sum(r["arms"][a]["turn_complete"] for r in rows) for a in ARMS})

def aggregate(root,out):
    ms=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(ms)==6 and all(m==ms[0] for m in ms);m=ms[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["encoder_revision"]==MODEL_REV and m["reranker_revision"]==RERANKER_REV and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    ids={r["id_hash"] for r in rows}
    assert len(rows)==len(ids)==48 and len(m["excluded"])==72 and not ids&set(m["excluded"])
    for t in TYPES:assert sorted(r["id_hash"] for r in rows if r["question_type"]==t)==m["ids"][t] and len(m["ids"][t])==PER_TYPE
    for r in rows:
        assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS)
        for k in ("turn","session"):
            p=r["pool"]
            assert p[k+"_total"]>0 and 0<=p[k+"_hit"]<=p[k+"_total"]
            assert p[k+"_complete"]==int(p[k+"_hit"]==p[k+"_total"])
        for a in r["arms"].values():
            assert a["documents"]==K
            for k in ("turn","session"):
                assert a[k+"_total"]==r["pool"][k+"_total"] and 0<=a[k+"_hit"]<=r["pool"][k+"_hit"]
                assert a[k+"_complete"]==int(a[k+"_hit"]==a[k+"_total"])
    payload={**m,"summary":{"all":summarize(rows),**{t:summarize([r for r in rows if r["question_type"]==t]) for t in TYPES}},
        "error_decomposition":decomposition(rows),"paired_intervals":intervals(rows)}
    out.mkdir(parents=True,exist_ok=True);(out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
