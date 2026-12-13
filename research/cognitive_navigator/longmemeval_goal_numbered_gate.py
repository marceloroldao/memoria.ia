"""M12.3: paired retrieval using the validated numbered-line planner protocol."""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
from .planner_wire_format_gate import MODELS,LINE_PROMPT,generate,parse_lines
from .longmemeval_goal_capacity_gate import sample,evaluate,ARMS
from .longmemeval_dense_gate import Encoder,MODEL,MODEL_REV
from .longmemeval_retrieval_gate import REV,TYPES
from .longmemeval_remainder_gate import SHA256
from .longmemeval_shortlist_gate import id_hash

PROTOCOL="mcn-goal-numbered-views-v1"

class LinePlanner:
    def __init__(self,which):
        name,revision=MODELS[which]
        self.tok=AutoTokenizer.from_pretrained(name,revision=revision,trust_remote_code=False)
        self.model=AutoModelForCausalLM.from_pretrained(name,revision=revision,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).eval().cpu()
    def views(self,question):
        text,meta=generate(self.model,self.tok,LINE_PROMPT,question)
        self.last_reason=parse_lines(text,question)
        valid=self.last_reason=="valid"
        views=[s[3:].strip() for s in text.splitlines()] if valid else [question,question]
        assert len(views)==2
        return views,valid,meta["generated_tokens"]

def run(source,out,which,typ):
    assert which in MODELS and typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    entries=sample(json.loads(source.read_bytes()))
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,encoder=MODEL,encoder_revision=MODEL_REV,
        models={k:list(v) for k,v in MODELS.items()},provider_calls=0,
        ids={t:sorted(id_hash(r) for r in entries if r["question_type"]==t) for t in TYPES})
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder();planner=LinePlanner(which)
    selected=[r for r in entries if r["question_type"]==typ]
    assert len(selected)==4
    for i,entry in enumerate(selected):
        result=evaluate(entry,encoder,planner);result["model"]=which
        (out/f"case-{i:02d}.json").write_text(json.dumps(result,sort_keys=True))
        print(json.dumps(dict(case=i,model=which,type=typ,valid_plan=result["valid_plan"],reason=result["plan_reason"],hits={a:v["turn_hit"] for a,v in result["arms"].items()}),sort_keys=True),flush=True)

def summarize(rows):
    base="dense_original"
    return dict(queries=len(rows),valid_plans=sum(r["valid_plan"] for r in rows),
        reasons=dict(Counter(r["plan_reason"] for r in rows)),generated_tokens=sum(r["generated_tokens"] for r in rows),
        chunks=sum(r["chunks"] for r in rows),
        timing={k:sum(r["timing"][k] for r in rows) for k in rows[0]["timing"]},
        pools={a:{k:sum(r["pools"][a][k] for r in rows) for k in rows[0]["pools"][a]} for a in rows[0]["pools"]},
        arms={a:{k:sum(r["arms"][a][k] for r in rows) for k in rows[0]["arms"][a]} for a in ARMS},
        paired={a:{metric:{direction:sum((r["arms"][a][metric]>r["arms"][base][metric]) if direction=="gain" else
          (r["arms"][a][metric]<r["arms"][base][metric]) if direction=="loss" else
          (r["arms"][a][metric]==r["arms"][base][metric]) for r in rows)
          for direction in ("gain","loss","tie")} for metric in ("turn_hit","turn_complete","session_hit","session_complete")} for a in ARMS if a!=base})

def aggregate(root,out):
    ms=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(ms)==12 and all(m==ms[0] for m in ms);m=ms[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["encoder_revision"]==MODEL_REV and m["provider_calls"]==0
    assert m["models"]=={k:list(v) for k,v in MODELS.items()}
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==48 and len({(r["model"],r["id_hash"]) for r in rows})==48
    summary={}
    for which in MODELS:
        rs=[r for r in rows if r["model"]==which]
        assert len(rs)==24
        for t in TYPES:assert sorted(r["id_hash"] for r in rs if r["question_type"]==t)==m["ids"][t] and len(m["ids"][t])==4
        for r in rs:
            assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS)
            assert r["plan_reason"] in ("valid","format","shape","string","duplicate")
            assert r["valid_plan"]==int(r["plan_reason"]=="valid")
            for a in r["arms"].values():
                assert a["documents"]<=12
                for key in ("turn","session"):
                    assert 0<=a[key+"_hit"]<=a[key+"_total"]
                    assert a[key+"_complete"]==int(a[key+"_total"]>0 and a[key+"_hit"]==a[key+"_total"])
        s=summarize(rs)
        assert (s["arms"]["dense_original"]["turn_hit"],s["arms"]["dense_original"]["turn_complete"])==(33,20)
        assert s["pools"]["original"]["turn_hit"]==39
        summary[which]={"all":s,**{t:summarize([r for r in rs if r["question_type"]==t]) for t in TYPES}}
    # Baseline parity checked case by case, not timing or model proposals.
    left={r["id_hash"]:r for r in rows if r["model"]=="small"}
    right={r["id_hash"]:r for r in rows if r["model"]=="large"}
    assert left.keys()==right.keys()
    for key in left:
        for a in ("dense_original","lexical_views_fusion","lexical_views_balanced"):
            assert left[key]["arms"][a]==right[key]["arms"][a]
    payload={**m,"summary":summary}
    out.mkdir(parents=True,exist_ok=True);(out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],sys.argv[5])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
