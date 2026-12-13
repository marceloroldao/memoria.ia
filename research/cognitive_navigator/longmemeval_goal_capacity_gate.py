"""M12.1: paired planner-capacity replication with rejection diagnostics."""
import hashlib,json,sys
from fractions import Fraction
from pathlib import Path
from time import perf_counter_ns
import numpy as np
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
from .longmemeval_dense_gate import Encoder,MODEL,MODEL_REV,PREFIX
from .longmemeval_retrieval_gate import REV,TYPES,flatten,VolatileObservations
from .longmemeval_remainder_gate import SHA256
from .longmemeval_shortlist_gate import split,id_hash,fill
from .dialogue_evidence_gate import Lexical,K
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize

PROTOCOL="mcn-goal-query-views-capacity-v1"
PLANNER="Qwen/Qwen2.5-1.5B-Instruct"
ARMS=("dense_original","lexical_views_fusion","planner_views_fusion",
      "lexical_views_balanced","planner_views_balanced")

def sample(data):
    excluded={id_hash(r) for v in split(data).values() for r in v}
    chosen=[]
    for t in TYPES:
        eligible=[r for r in data if r["question_type"]==t and not r["question_id"].endswith("_abs") and id_hash(r) not in excluded]
        eligible.sort(key=lambda r:hashlib.sha256(("mcn-m12.0:"+r["question_id"]).encode()).hexdigest())
        assert len(eligible)>=4
        chosen.extend(eligible[:4])
    assert len({id_hash(r) for r in chosen})==24
    return chosen

class Planner:
    def __init__(self,revision):
        assert len(revision)==40 and all(c in "0123456789abcdef" for c in revision)
        self.tok=AutoTokenizer.from_pretrained(PLANNER,revision=revision,trust_remote_code=False)
        self.model=AutoModelForCausalLM.from_pretrained(PLANNER,revision=revision,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).eval().cpu()
    def views(self,question):
        messages=[{"role":"system","content":"You propose search queries for a memory archive. Given only a question, output a JSON array of exactly two short English search queries for complementary evidence needed to answer it. Preserve named entities and time constraints when relevant. Do not answer, invent facts, or output commentary."},{"role":"user","content":question}]
        tokens=self.tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        with torch.inference_mode():
            output=self.model.generate(input_ids=tokens,attention_mask=torch.ones_like(tokens),max_new_tokens=96,do_sample=False,pad_token_id=self.tok.eos_token_id)
        generated=self.tok.decode(output[0,tokens.shape[1]:],skip_special_tokens=True).strip()
        count=int(output.shape[1]-tokens.shape[1])
        self.last_reason="valid"
        try:
            obj=json.loads(generated)
        except (ValueError,TypeError):
            self.last_reason="json"
            return [question,question],False,count
        if not isinstance(obj,list) or len(obj)!=2:
            self.last_reason="shape"
        elif not all(isinstance(v,str) and 0<len(v.strip())<=300 for v in obj):
            self.last_reason="string"
        else:
            views=[v.strip() for v in obj]
            if len({question.casefold(),*(v.casefold() for v in views)})==3:
                return views,True,count
            self.last_reason="duplicate"
        return [question,question],False,count

def lexical_views(question,texts):
    lex=Lexical(texts)
    words=list(dict.fromkeys(tokenize(question)))
    # Two deterministic lexical facets, preserving original term order in each.
    ranked=sorted(words,key=lambda w:(-lex.idf.get(w,0),w))
    groups=[set(ranked[::2]),set(ranked[1::2])]
    return [" ".join(w for w in words if w in g) or question for g in groups]

def fusion(rankings):
    scores={}
    for ranking in rankings:
        for rank,j in enumerate(ranking[:48],1):scores[j]=scores.get(j,Fraction(0))+Fraction(1,12+rank)
    return sorted(scores,key=lambda j:(-scores[j],j))[:K]

def balanced(rankings):
    # Same 6/3/3 output allocation, backfill from all views on duplicates.
    return fill((rankings[0][:6],rankings[1][:3],rankings[2][:3],*rankings),K)

def evaluate(entry,encoder,planner):
    texts,mapping,query=flatten(entry)
    question=entry["question"]
    prefix=f"Question date: {entry['question_date']}.\n"
    t=perf_counter_ns();lex_views=lexical_views(question,texts);lex_ns=perf_counter_ns()-t
    t=perf_counter_ns();plan_views,valid,generated=planner.views(question);plan_ns=perf_counter_ns()-t
    chunks=[];owners=[]
    t=perf_counter_ns()
    for i,text in enumerate(texts):
        parts=encoder.chunks(text);chunks.extend(parts);owners.extend([i]*len(parts))
    v=encoder.encode(chunks);doc_ns=perf_counter_ns()-t
    def rank(q):
        t=perf_counter_ns()
        qv=encoder.encode(encoder.chunks(PREFIX+q))
        sims=(v@qv.T).max(axis=1)
        scores=np.full(len(texts),-np.inf,dtype=np.float32)
        np.maximum.at(scores,np.asarray(owners),sims)
        assert np.isfinite(scores).all()
        return sorted(range(len(texts)),key=lambda j:(-float(scores[j]),j)),perf_counter_ns()-t
    original,orig_ns=rank(query)
    lex=[];plan=[];lex_rank_ns=0;plan_rank_ns=0
    for q in lex_views:
        r,ns=rank(prefix+q);lex.append(r);lex_rank_ns+=ns
    for q in plan_views:
        r,ns=rank(prefix+q);plan.append(r);plan_rank_ns+=ns
    lr=[original,*lex];pr=[original,*plan]
    selected={"dense_original":original[:K],"lexical_views_fusion":fusion(lr),"planner_views_fusion":fusion(pr),
        "lexical_views_balanced":balanced(lr),"planner_views_balanced":balanced(pr)}
    pools={"original":set(original[:48]),"lexical":set().union(*(r[:48] for r in lr)),
           "planner":set().union(*(r[:48] for r in pr))}
    # The planner only proposes text queries; evidence passes through the real
    # structural witness gate. No planner text is ingested as an observation.
    t=perf_counter_ns();raw=VolatileObservations();ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
    rows=raw.ordered_from();before=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    index=StructuralTrajectoryIndex();index.sync_observations(raw);snapshot=index.snapshot()
    tids={r.sequence:r.trajectory_id for r in snapshot}
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=128,max_rows=64,max_seconds=120)
    init_ns=perf_counter_ns()-t
    for a,sel in selected.items():
        assert len(sel)==len(set(sel)) and len(sel)<=K
        for j in sel:
            w=nav.witnesses(tids[j]);assert w["status"]=="observed" and w["source_text"]==texts[j] and w["observation_id"]==ids[j]
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    # Labels consulted only after outputs and pools fixed.
    gt={j for j,(si,ti,sid) in enumerate(mapping) if entry["haystack_sessions"][si][ti].get("has_answer") is True}
    gs=set(entry["answer_session_ids"]);assert gt and gs
    def score(sel):
        s=set(sel);ss={mapping[j][2] for j in s}
        return dict(turn_hit=len(gt&s),turn_total=len(gt),turn_complete=int(gt<=s),session_hit=len(gs&ss),session_total=len(gs),session_complete=int(gs<=ss))
    return dict(id_hash=id_hash(entry),question_type=entry["question_type"],records=len(texts),chunks=len(chunks),
        logical_memory_unchanged=True,valid_plan=int(valid),plan_reason=planner.last_reason,generated_tokens=generated,
        timing=dict(document_ns=doc_ns,original_rank_ns=orig_ns,lexical_views_ns=lex_ns+lex_rank_ns,planner_views_ns=plan_ns+plan_rank_ns,planner_generate_ns=plan_ns,core_init_ns=init_ns),
        pools={a:{**score(s),"candidates":len(s)} for a,s in pools.items()},
        arms={a:{**score(s),"documents":len(s),"words":sum(len(texts[j].split()) for j in s)} for a,s in selected.items()})

def run(source,out,typ,revision):
    assert typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    entries=sample(json.loads(source.read_bytes()))
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,encoder=MODEL,encoder_revision=MODEL_REV,
        planner=PLANNER,planner_revision=revision,provider_calls=0,ids={t:sorted(id_hash(r) for r in entries if r["question_type"]==t) for t in TYPES})
    out.mkdir(parents=True,exist_ok=True);(out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder();planner=Planner(revision)
    for i,r in enumerate(x for x in entries if x["question_type"]==typ):
        result=evaluate(r,encoder,planner)
        (out/f"case-{i:02d}.json").write_text(json.dumps(result,sort_keys=True))
        print(json.dumps(dict(case=i,type=typ,valid_plan=result["valid_plan"],plan_reason=result["plan_reason"],hits={a:v["turn_hit"] for a,v in result["arms"].items()}),sort_keys=True),flush=True)

def aggregate(root,out):
    ms=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(ms)==6 and all(m==ms[0] for m in ms);m=ms[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["encoder_revision"]==MODEL_REV and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==24 and len({r["id_hash"] for r in rows})==24
    for t in TYPES:assert sorted(r["id_hash"] for r in rows if r["question_type"]==t)==m["ids"][t] and len(m["ids"][t])==4
    for r in rows:
        assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS)
        assert r["plan_reason"] in ("valid","json","shape","string","duplicate") and r["valid_plan"]==int(r["plan_reason"]=="valid")
        for a in r["arms"].values():assert a["documents"]<=K and 0<=a["turn_hit"]<=a["turn_total"] and 0<=a["session_hit"]<=a["session_total"]
    def summarize(rs):
        return dict(queries=len(rs),valid_plans=sum(r["valid_plan"] for r in rs),reasons={reason:sum(r["plan_reason"]==reason for r in rs) for reason in ("valid","json","shape","string","duplicate")},generated_tokens=sum(r["generated_tokens"] for r in rs),
            chunks=sum(r["chunks"] for r in rs),timing={k:sum(r["timing"][k] for r in rs) for k in rs[0]["timing"]},
            pools={a:{k:sum(r["pools"][a][k] for r in rs) for k in rs[0]["pools"][a]} for a in rs[0]["pools"]},
            arms={a:{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a]} for a in ARMS})
    payload={**m,"summary":{"all":summarize(rows),**{t:summarize([r for r in rows if r["question_type"]==t]) for t in TYPES}}}
    assert (payload["summary"]["all"]["arms"]["dense_original"]["turn_hit"],payload["summary"]["all"]["arms"]["dense_original"]["turn_complete"])==(33,20)
    assert payload["summary"]["all"]["pools"]["original"]["turn_hit"]==39
    out.mkdir(parents=True,exist_ok=True);(out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4],sys.argv[5])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
