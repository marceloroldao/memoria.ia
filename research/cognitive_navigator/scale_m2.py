"""Native BDR scale pilot with matched corpus, deterministic BM25 and bounded full history."""
import hashlib
import json
import math
import os
import random
import secrets
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import resource
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_text_recall import structural_text_symbol, TEXT_ADAPTER_FORMAT
from memoria_resolutiva.textual import tokenize
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from .m1 import TextNavigator, Dispatcher, canonical_json
from .pilot_m2 import TrackingDispatcher, score, full_history, BASELINE_INSTRUCTIONS
from .agent import run_agent
from .live_m2 import OpenAIModel

SIZES=(100,1000,10000)
SCOPE="mcn-scale"
CONTEXT_LIMIT=24000
K=12

def fixture(seed,n):
    rng=random.Random(seed)
    labels=["Nex"+format(rng.getrandbits(48),"012x") for _ in range(3)]
    a,b,c=labels
    value="Val"+format(rng.getrandbits(48),"012x")
    facts=[f"Minha antena tem identificação {a}.",f"A antena {a} está conectada ao controlador {b}.",f"O código do controlador {b} é {value}."]
    noise=[]
    # Nested noise distribution; a fixed limited number of hard lexical distractors.
    for i in range(n-3):
        x="Aux"+format(rng.getrandbits(48),"012x")
        y="Tag"+format(rng.getrandbits(48),"012x")
        if i<6:
            t=f"A antena {x} está conectada ao controlador {y}."
        elif i<12:
            t=f"O código do controlador {x} é {y}."
        else:
            t=f"Registro {x} contém referência {y} no setor {i%19}."
        noise.append(t)
    texts=facts+noise
    random.Random(seed ^ n).shuffle(texts)
    return {"name":"scale_indirect","facts":texts,"question":"Qual é o código do controlador ao qual minha antena está conectada? Responda somente o código.",
            "status":"answered","expected":value,"required":[texts.index(t) for t in facts]}

def ingest(raw,text,seq):
    # Exact canonical textual event format, batching raw ingestion without association
    # sync per observation. This experiment measures raw+trajectory only, not association runtime.
    encoded=text.encode("utf-8")
    envelope,_=raw.append({"version":1,"source_id":"scale-fixture","sequence":seq,"byte_offset":seq,
        "byte_length":len(encoded),"trail":[structural_text_symbol(t) for t in tokenize(text)],
        "relation_ids":[],"signature":hashlib.blake2b(encoded,digest_size=8).hexdigest(),"resolution":1},
        provenance={"hierarchy_id":SCOPE,"adapter":TEXT_ADAPTER_FORMAT,"source_text":text,"source_kind":"synthetic"})
    return envelope["observation_id"]

def bm25_rank(texts,question,k=K):
    docs=[Counter(tokenize(t)) for t in texts]
    lengths=[sum(d.values()) for d in docs]
    avg=sum(lengths)/max(1,len(docs))
    q=set(tokenize(question))
    df={w:sum(w in d for d in docs) for w in q}
    idf={w:math.log1p((len(docs)-v+0.5)/(v+0.5)) for w,v in df.items()}
    def rank(i):
        d=docs[i]; norm=1.2*(0.25+0.75*lengths[i]/max(1,avg))
        return sum(idf[w]*d[w]*2.2/(d[w]+norm) for w in q if d[w])
    return sorted(range(len(docs)),key=lambda i:(-rank(i),i))[:k]

def select_control(case,ids,indices):
    # Scorer must refer to original required IDs, not remapped or accidentally leaked.
    selected=dict(case)
    selected["facts"]=[case["facts"][i] for i in indices]
    selected["required"]=[indices.index(i) for i in case["required"] if i in indices]
    return selected,[ids[i] for i in indices]

def control(case,ids,indices,model):
    sub,sub_ids=select_control(case,ids,indices)
    payload=canonical_json({"question":case["question"],"observations":[{"observation_id":i,"source_text":t} for i,t in zip(sub_ids,sub["facts"])]})
    size=len(payload.encode("utf-8"))+len(BASELINE_INSTRUCTIONS.encode("utf-8"))
    required={ids[i] for i in case["required"]}
    recall=len(required & set(sub_ids))
    if size>CONTEXT_LIMIT:
        return {"status":"context_cap_exceeded","context_bytes":size,"required_retrieved":recall,"model_calls":0}
    result=full_history(sub,sub_ids,model)
    result.update(context_bytes=size,required_retrieved=recall)
    if "result" in result:
        result["score"]=score(case,ids,result["result"],set(sub_ids))
    return result

def run_scale(seed,n,model,backend="bdr"):
    case=fixture(seed,n)
    with TemporaryDirectory() as tmp:
        root=Path(tmp);opts={"backend":backend,"allow_fallback":False}
        t=monotonic()
        raw=StructuralObservationStore(root/"raw",**opts)
        ids=[ingest(raw,t,i) for i,t in enumerate(case["facts"])]
        ingest_ms=(monotonic()-t)*1000
        t=monotonic()
        runtime=PersistentStructuralTrajectoryRuntimeV2(raw,root/"traj",**opts)
        build_ms=(monotonic()-t)*1000
        t=monotonic()
        raw=StructuralObservationStore(root/"raw",**opts)
        runtime=PersistentStructuralTrajectoryRuntimeV2(raw,root/"traj",**opts)
        reopen_ms=(monotonic()-t)*1000
        assert runtime.status()["backend"]==backend and runtime.replayed_on_open==0
        assert runtime.index.count==n and raw.count==n
        before=runtime.snapshot_bytes()
        rows=raw.ordered_from(0)
        raw_index_before=raw.index_path.read_bytes()
        t=monotonic()
        nav=TextNavigator(runtime.index,hierarchy_id=SCOPE,observations=rows,max_seconds=120)
        init_ms=(monotonic()-t)*1000
        gate=TrackingDispatcher(nav,max_calls=16,max_output_bytes=32000,max_seconds=120,trace_synthetic=True)
        out=run_agent(model,gate,case["question"],guided=True,reserve_final=True,max_rounds=6,max_calls=16,
                      max_input_bytes=CONTEXT_LIMIT,max_total_input_bytes=100000)
        result={"n":n,"seed":str(seed),"backend":backend,"ingest_ms":ingest_ms,"build_ms":build_ms,
                "cold_reopen_ms":reopen_ms,"navigator_init_ms":init_ms,
                "snapshot_bytes":len(before),"raw_text_bytes":sum(len(t.encode("utf-8")) for t in case["facts"]),
                "disk_file_bytes":sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
                "process_peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "question":case["question"],"expected":case["expected"],
                "required_ids":[ids[i] for i in case["required"]],
                "required_facts":[case["facts"][i] for i in case["required"]],
                "mcn":{"result":out,"score":score(case,ids,out,gate.delivered),"required_retrieved":len(set(gate.delivered)&{ids[i] for i in case["required"]}),"trace":gate.trace},
                "logical_memory_unchanged":before==runtime.snapshot_bytes() and rows==raw.ordered_from(0) and raw_index_before==raw.index_path.read_bytes()}
        if out["status"] in ("provider_error","usage_unavailable"):
            return result
        t=monotonic()
        indices=bm25_rank(case["facts"],case["question"])
        rank_ms=(monotonic()-t)*1000
        result["bm25"]=control(case,ids,indices,model)
        result["bm25"]["rank_ms"]=rank_ms
        if result["bm25"].get("status")=="provider_error" or not result["bm25"].get("metrics",{}).get("usage_complete",False):
            return result
        result["full_history"]=control(case,ids,list(range(n)),model)
        # Independent structural query probe: large overlap must fail closed, not silently truncate.
        probe=Dispatcher(TextNavigator(runtime.index,hierarchy_id=SCOPE,observations=rows,max_seconds=120))
        t=monotonic()
        p=probe.call("locate_text",{"fragment":"registro"})
        result["broad_query_probe"]={"status":p.get("data",{}).get("status",p["status"]),"ms":(monotonic()-t)*1000}
        return result

def main():
    seed=secrets.randbits(64)
    name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    key=os.getenv("OPENAI_API_KEY")
    report={"protocol":"mcn-scale-v1","seed":str(seed),"model":name,"sizes":SIZES,"max_provider_calls":27,
            "context_cap_bytes":CONTEXT_LIMIT,"bm25_k":K,"cases":[],"status":"completed"}
    if not native_bdr_available():
        report["status"]="blocked_native_bdr"
    elif not key:
        report["status"]="blocked_missing_provider_key"
    else:
        model=OpenAIModel(key,name)
        for n in SIZES:
            item=run_scale(seed,n,model)
            report["cases"].append(item)
            # Persist each completed size immediately, even if the next size times out.
            print("MCN_SCALE_CASE "+canonical_json(item),flush=True)
            if model.failure or item["mcn"]["result"]["status"] in ("provider_error","usage_unavailable") or any(
                    v.get("status")=="provider_error" or ("metrics" in v and not v["metrics"].get("usage_complete"))
                    for v in (item.get("bm25",{}),item.get("full_history",{}))):
                report["status"]="stopped_provider_or_usage"
                break
            if not item["logical_memory_unchanged"]:
                report["status"]="security_gate_failed"
                break
        if model.failure:
            report["provider_failure"]=model.failure
    target=Path("benchmark-results/mcn-scale.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("MCN_SCALE_RESULT "+canonical_json(report),flush=True)
    if report["status"] in ("blocked_native_bdr","security_gate_failed"):
        raise SystemExit("native/security gate failed")

if __name__=="__main__":
    main()
