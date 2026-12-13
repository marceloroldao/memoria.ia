"""M12.2: diagnose planner wire-format failures without retrieval or labels."""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
from time import perf_counter_ns
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
from .longmemeval_goal_capacity_gate import sample
from .longmemeval_remainder_gate import SHA256
from .longmemeval_retrieval_gate import TYPES

PROTOCOL="mcn-planner-wire-format-v1"
MODELS={
    "small":("Qwen/Qwen2.5-0.5B-Instruct","7ae557604adf67be50417f59c2c2f167def9a775"),
    "large":("Qwen/Qwen2.5-1.5B-Instruct","989aa7980e4cf806f80c7fef2b1adb7bc71aa306"),
}
JSON_PROMPT="You propose search queries for a memory archive. Given only a question, output a JSON array of exactly two short English search queries for complementary evidence needed to answer it. Preserve named entities and time constraints when relevant. Do not answer, invent facts, or output commentary."
LINE_PROMPT="You propose search queries for a memory archive. Given only a question, output exactly two lines, starting with '1. ' and '2. ', each containing a short English search query for complementary evidence needed to answer it. Preserve named entities and time constraints when relevant. Do not answer, invent facts, or output commentary."

def validate(obj,question):
    if not isinstance(obj,list) or len(obj)!=2:return "shape"
    if not all(isinstance(v,str) and 0<len(v.strip())<=300 for v in obj):return "string"
    return "valid" if len({question.casefold(),*(v.strip().casefold() for v in obj)})==3 else "duplicate"

def parse_json(text,question):
    try:obj=json.loads(text)
    except (ValueError,TypeError):return "json"
    return validate(obj,question)

def unwrap(text):
    # Only accept a complete single outer fenced block, no arbitrary substring extraction.
    lines=text.splitlines()
    if len(lines)>=3 and lines[0].strip().casefold() in ("```","```json") and lines[-1].strip()=="```" and not any("```" in x for x in lines[1:-1]):
        return "\n".join(lines[1:-1]).strip(),True
    return text,False

def parse_lines(text,question):
    lines=text.splitlines()
    if len(lines)!=2 or not lines[0].startswith("1. ") or not lines[1].startswith("2. "):return "format"
    return validate([lines[0][3:],lines[1][3:]],question)

def features(text):
    return dict(empty=int(not text),starts_array=int(text.startswith("[")),
                ends_array=int(text.endswith("]")),starts_fence=int(text.startswith("```")),
                contains_array_open=int("[" in text),contains_array_close=int("]" in text),
                contains_fence=int("```" in text),characters=len(text),lines=len(text.splitlines()))

def generate(model,tok,prompt,question):
    tokens=tok.apply_chat_template([{"role":"system","content":prompt},{"role":"user","content":question}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    t=perf_counter_ns()
    with torch.inference_mode():
        output=model.generate(input_ids=tokens,attention_mask=torch.ones_like(tokens),max_new_tokens=96,do_sample=False,pad_token_id=tok.eos_token_id)
    elapsed=perf_counter_ns()-t
    new=output[0,tokens.shape[1]:]
    return tok.decode(new,skip_special_tokens=True).strip(),dict(generated_tokens=int(new.numel()),generation_ns=elapsed,at_cap=int(new.numel()==96),ends_eos=int(new.numel()>0 and int(new[-1])==tok.eos_token_id))

def run(source,out,which):
    assert which in MODELS
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    entries=sample(json.loads(source.read_bytes()))
    manifest=dict(protocol=PROTOCOL,sha256=SHA256,models=MODELS,ids=sorted(hashlib.sha256(r["question_id"].encode()).hexdigest() for r in entries),provider_calls=0)
    out.mkdir(parents=True,exist_ok=True);(out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    name,rev=MODELS[which]
    tok=AutoTokenizer.from_pretrained(name,revision=rev,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(name,revision=rev,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).eval().cpu()
    for i,entry in enumerate(entries):
        question=entry["question"]
        outputs={}
        # Rotate prompt order, neither output is passed into the other call.
        prompts=[("json",JSON_PROMPT),("lines",LINE_PROMPT)]
        if i%2:prompts.reverse()
        for key,prompt in prompts:
            text,meta=generate(model,tok,prompt,question)
            result={**meta,**features(text)}
            if key=="json":
                inner,fenced=unwrap(text)
                result.update(strict=parse_json(text,question),unwrapped=parse_json(inner,question),complete_outer_fence=int(fenced))
            else:result.update(strict=parse_lines(text,question))
            outputs[key]=result
        row=dict(model=which,id_hash=hashlib.sha256(entry["question_id"].encode()).hexdigest(),question_type=entry["question_type"],outputs=outputs)
        (out/f"case-{i:02d}.json").write_text(json.dumps(row,sort_keys=True))
        print(json.dumps(dict(case=i,model=which,json=outputs["json"]["strict"],unwrapped=outputs["json"]["unwrapped"],lines=outputs["lines"]["strict"]),sort_keys=True),flush=True)

def aggregate(root,out):
    manifests=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(manifests)==2 and manifests[0]==manifests[1];m=manifests[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==48
    summary={}
    for which in MODELS:
        selected=[r for r in rows if r["model"]==which]
        assert len(selected)==24 and sorted(r["id_hash"] for r in selected)==m["ids"]
        assert Counter(r["question_type"] for r in selected)==dict.fromkeys(TYPES,4)
        j=[r["outputs"]["json"] for r in selected];l=[r["outputs"]["lines"] for r in selected]
        assert all(r["strict"]!="valid" or r["unwrapped"]=="valid" for r in j)
        summary[which]=dict(questions=24,json_strict=dict(Counter(r["strict"] for r in j)),json_unwrapped=dict(Counter(r["unwrapped"] for r in j)),
            line_strict=dict(Counter(r["strict"] for r in l)),
            json_features={k:sum(r[k] for r in j) for k in j[0] if isinstance(j[0][k],int)},
            line_features={k:sum(r[k] for r in l) for k in l[0] if isinstance(l[0][k],int)})
    payload={**m,"summary":summary}
    out.mkdir(parents=True,exist_ok=True);(out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
