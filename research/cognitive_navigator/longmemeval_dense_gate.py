"""M11.2: fixed local dense retrieval control; no semantic encoder in core."""
import hashlib,json,sys
from fractions import Fraction
from pathlib import Path
from time import perf_counter_ns
import numpy as np
import torch
from transformers import AutoModel,AutoTokenizer
from .longmemeval_retrieval_gate import choose,flatten,VolatileObservations,REV,TYPES
from .longmemeval_remainder_gate import SHA256
from .dialogue_evidence_gate import Lexical,K
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex

MODEL="BAAI/bge-small-en-v1.5"
MODEL_REV="35baf7769a878409ff46ec41bf2e8f8ae9cc335a"
PREFIX="Represent this sentence for searching relevant passages: "
ARMS=("bm25","dense","hybrid","bm25_session","dense_session","hybrid_session")
WINDOW=510
STRIDE=446
BATCH=16

class Encoder:
    def __init__(self):
        self.tokenizer=AutoTokenizer.from_pretrained(MODEL,revision=MODEL_REV,trust_remote_code=False)
        self.model=AutoModel.from_pretrained(MODEL,revision=MODEL_REV,trust_remote_code=False,use_safetensors=True).eval().cpu()
        assert self.tokenizer.num_special_tokens_to_add(pair=False)==2
        assert self.model.config.max_position_embeddings>=WINDOW+2
    def chunks(self,text):
        ids=self.tokenizer.encode(text,add_special_tokens=False,truncation=False,verbose=False)
        chunks=[]
        for start in range(0,max(1,len(ids)),STRIDE):
            chunks.append(ids[start:start+WINDOW])
            if start+WINDOW>=len(ids):break
        return chunks
    def encode(self,chunks):
        result=np.empty((len(chunks),self.model.config.hidden_size),dtype=np.float32)
        order=sorted(range(len(chunks)),key=lambda i:(len(chunks[i]),i))
        with torch.inference_mode():
            for k in range(0,len(order),BATCH):
                idx=order[k:k+BATCH]
                seq=[self.tokenizer.build_inputs_with_special_tokens(chunks[i]) for i in idx]
                inputs=self.tokenizer.pad({"input_ids":seq},padding=True,return_tensors="pt")
                v=self.model(**inputs).last_hidden_state[:,0]
                v=torch.nn.functional.normalize(v,p=2,dim=1).numpy()
                result[idx]=v
        assert np.isfinite(result).all()
        return result
    def rank(self,texts,query):
        chunks=[];owners=[]
        for i,text in enumerate(texts):
            parts=self.chunks(text)
            chunks.extend(parts);owners.extend([i]*len(parts))
        t=perf_counter_ns()
        v=self.encode(chunks)
        doc_ns=perf_counter_ns()-t
        t=perf_counter_ns()
        q=self.encode(self.chunks(PREFIX+query))
        # Every turn is represented by all its windows; max over chunk pairs.
        similarities=(v@q.T).max(axis=1)
        scores=np.full(len(texts),-np.inf,dtype=np.float32)
        np.maximum.at(scores,np.asarray(owners),similarities)
        rank=sorted(range(len(texts)),key=lambda i:(-float(scores[i]),i))
        assert len(rank)==len(texts) and np.isfinite(scores).all()
        return rank,dict(chunks=len(chunks),document_encode_ns=doc_ns,query_rank_ns=perf_counter_ns()-t,
                         embedding_bytes=int(v.nbytes))

def hybrid(lex,dense):
    scores={}
    for ranking in (lex[:48],dense[:48]):
        for rank,i in enumerate(ranking,1):scores[i]=scores.get(i,Fraction(0))+Fraction(1,12+rank)
    return sorted(scores,key=lambda i:(-scores[i],i))

def session_expand(ranking,mapping):
    # Same generic rule for all three controls; restrict expansion to a session.
    roots=ranking[:8]; chosen=list(roots);rank={i:k for k,i in enumerate(ranking)}
    candidates=set()
    for i in roots:
        for j in (i-1,i+1):
            if 0<=j<len(mapping) and mapping[i][0]==mapping[j][0] and j not in chosen:candidates.add(j)
    chosen.extend(sorted(candidates,key=lambda j:(min(abs(j-i) for i in roots if mapping[i][0]==mapping[j][0]),rank.get(j,10**9),j)))
    return list(dict.fromkeys(chosen+ranking))[:K]

def evaluate(entry,encoder):
    texts,mapping,query=flatten(entry)
    t=perf_counter_ns()
    raw=VolatileObservations();ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
    rows=raw.ordered_from();index=StructuralTrajectoryIndex();index.sync_observations(raw)
    snapshot=index.snapshot();tids={r.sequence:r.trajectory_id for r in snapshot}
    before=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    # Instantiate navigator after encoding, so encoder time does not consume its deadline.
    init_ns=perf_counter_ns()-t
    t=perf_counter_ns();lex=Lexical(texts).rank(query)[0];lex_ns=perf_counter_ns()-t
    t=perf_counter_ns();dense,enc=encoder.rank(texts,query);dense_ns=perf_counter_ns()-t
    t=perf_counter_ns();mix=hybrid(lex,dense);hybrid_ns=perf_counter_ns()-t
    rankings={"bm25":lex,"dense":dense,"hybrid":mix}
    lists={a:v[:K] for a,v in rankings.items()}
    for a,v in rankings.items():lists[a+"_session"]=session_expand(v,mapping)
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=128,max_rows=64,max_seconds=120)
    metrics={}
    for a,selected in lists.items():
        assert len(selected)==len(set(selected)) and len(selected)<=K
        t=perf_counter_ns()
        for j in selected:
            w=nav.witnesses(tids[j])
            assert w["status"]=="observed" and w["source_text"]==texts[j] and w["observation_id"]==ids[j]
        metrics[a]=dict(documents=len(selected),words=sum(len(texts[j].split()) for j in selected),witness_ns=perf_counter_ns()-t)
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    # Gold is read after all six outputs are frozen and verified.
    gold_sessions=set(entry["answer_session_ids"])
    gold_turns={j for j,(si,ti,sid) in enumerate(mapping) if entry["haystack_sessions"][si][ti].get("has_answer") is True}
    assert gold_sessions and gold_turns
    def score(selected):
        selected=set(selected);sessions={mapping[j][2] for j in selected}
        return dict(turn_hit=len(gold_turns&selected),turn_total=len(gold_turns),turn_complete=int(gold_turns<=selected),
                    session_hit=len(gold_sessions&sessions),session_total=len(gold_sessions),session_complete=int(gold_sessions<=sessions))
    pool=set().union(*(v[:48] for v in rankings.values()))
    return dict(id_hash=hashlib.sha256(entry["question_id"].encode()).hexdigest(),question_type=entry["question_type"],
        records=len(texts),init_ns=init_ns,lexical_ns=lex_ns,dense_ns=dense_ns,hybrid_ns=hybrid_ns,encoder=enc,
        pool=score(pool),pool_size=len(pool),logical_memory_unchanged=True,
        arms={a:{**metrics[a],**score(lists[a])} for a in ARMS})

def run(source,out,typ):
    assert typ in TYPES
    out.mkdir(parents=True,exist_ok=True)
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    pilot=choose(json.loads(source.read_bytes()))
    manifest=dict(protocol="mcn-longmemeval-dense-control-v1",revision=REV,sha256=SHA256,model=MODEL,model_revision=MODEL_REV,
        provider_calls=0,torch_version=str(torch.__version__),
        ids={t:sorted(hashlib.sha256(r["question_id"].encode()).hexdigest() for r in pilot if r["question_type"]==t) for t in TYPES})
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    selected=[r for r in pilot if r["question_type"]==typ]
    assert len(selected)==4
    torch.set_num_threads(2);torch.set_num_interop_threads(1)
    torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder()
    for i,entry in enumerate(selected):
        r=evaluate(entry,encoder)
        (out/f"case-{i:02d}.json").write_text(json.dumps(r,sort_keys=True))
        print(json.dumps({"case":i,"type":r["question_type"],"records":r["records"],"chunks":r["encoder"]["chunks"],"turn_hit":{a:r["arms"][a]["turn_hit"] for a in ARMS}},sort_keys=True),flush=True)

def aggregate(root,out):
    manifests=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(manifests)==6 and all(m==manifests[0] for m in manifests)
    m=manifests[0]
    assert m["model"]==MODEL and m["model_revision"]==MODEL_REV and m["sha256"]==SHA256 and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==24 and len({r["id_hash"] for r in rows})==24
    assert all(sorted(r["id_hash"] for r in rows if r["question_type"]==t)==m["ids"][t] and len(m["ids"][t])==4 for t in TYPES)
    for r in rows:
        assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS)
        for a in r["arms"].values():
            assert 0<=a["documents"]<=K
            for k in ("turn","session"):
                assert a[k+"_total"]==r["pool"][k+"_total"] and 0<=a[k+"_hit"]<=a[k+"_total"]
                assert a[k+"_complete"]==int(a[k+"_total"]>0 and a[k+"_hit"]==a[k+"_total"])
    def summarize(items):
        return dict(queries=len(items),pool={k:sum(r["pool"][k] for r in items) for k in items[0]["pool"]},
                    arms={a:{k:sum(r["arms"][a][k] for r in items) for k in items[0]["arms"][a]} for a in ARMS},
                    encoder={k:sum(r["encoder"][k] for r in items) for k in items[0]["encoder"]},
                    timing={k:sum(r[k] for r in items) for k in ("init_ns","lexical_ns","dense_ns","hybrid_ns")})
    summary={"all":summarize(rows),**{typ:summarize([r for r in rows if r["question_type"]==typ]) for typ in TYPES}}
    payload={**m,"summary":summary}
    assert (summary["all"]["arms"]["bm25"]["turn_hit"],summary["all"]["arms"]["bm25"]["turn_complete"],summary["all"]["arms"]["bm25"]["session_hit"],summary["all"]["arms"]["bm25"]["session_complete"])==(30,16,34,20)
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
