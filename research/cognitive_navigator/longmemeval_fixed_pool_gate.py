"""M12.4: fixed-pool ranking and deterministic evidence diversification."""
import hashlib,json,sys
from collections import Counter
from pathlib import Path
from fractions import Fraction
from time import perf_counter_ns
import numpy as np
import torch
from transformers import AutoTokenizer,AutoModelForSequenceClassification
from .longmemeval_dense_gate import Encoder,MODEL,MODEL_REV
from .longmemeval_goal_capacity_gate import sample
from .longmemeval_retrieval_gate import REV,TYPES,flatten,VolatileObservations
from .longmemeval_remainder_gate import SHA256
from .longmemeval_shortlist_gate import id_hash
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .dialogue_region_gate import address_postings
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.structural_text_recall import structural_text_symbol
from memoria_resolutiva.textual import tokenize

PROTOCOL="mcn-fixed-pool-selection-v1"
RERANKER="cross-encoder/ms-marco-MiniLM-L6-v2"
RERANKER_REV="fbf9045f293a58fa68636213c5e0cb8a2de5d45e"
POOL=48
K=12
ARMS=("dense","dense_session","dense_address","cross","cross_session","cross_address")

class Cross:
    def __init__(self):
        self.tok=AutoTokenizer.from_pretrained(RERANKER,revision=RERANKER_REV,trust_remote_code=False)
        self.model=AutoModelForSequenceClassification.from_pretrained(RERANKER,revision=RERANKER_REV,trust_remote_code=False,use_safetensors=True).eval().cpu()
        assert self.model.config.num_labels==1
    def rank(self,texts,query,pool):
        q=self.tok.encode(query,add_special_tokens=False,truncation=False,verbose=False)
        cap=min(512,self.model.config.max_position_embeddings)-len(q)-self.tok.num_special_tokens_to_add(pair=True)
        assert cap>=64
        stride=cap-32
        pairs=[];owners=[]
        for j in pool:
            ids=self.tok.encode(texts[j],add_special_tokens=False,truncation=False,verbose=False)
            for start in range(0,max(1,len(ids)),stride):
                pairs.append(self.tok.prepare_for_model(q,ids[start:start+cap],add_special_tokens=True,truncation=False,return_attention_mask=True))
                owners.append(j)
                if start+cap>=len(ids):break
        scores={j:-float("inf") for j in pool}
        order=sorted(range(len(pairs)),key=lambda i:(len(pairs[i]["input_ids"]),i))
        with torch.inference_mode():
            for k in range(0,len(order),16):
                idx=order[k:k+16]
                batch=self.tok.pad([pairs[i] for i in idx],padding=True,return_tensors="pt")
                values=self.model(**batch).logits.reshape(-1).cpu().tolist()
                assert len(values)==len(idx) and np.isfinite(values).all()
                for i,v in zip(idx,values):
                    j=owners[i];scores[j]=max(scores[j],v)
        assert all(np.isfinite(v) for v in scores.values())
        return sorted(pool,key=lambda j:(-scores[j],j)),len(pairs)

def diversify(ranking,mapping,addresses,posts,query,mode):
    # Rank-based relevance is shared; reward new sessions OR uncovered query
    # addresses. Fixed equal bonus, no gold, no semantic inference.
    n=len(ranking)
    utility={j:Fraction(n-i,n) for i,j in enumerate(ranking)}
    q={structural_text_symbol(t) for t in tokenize(query)}
    # Exclude ubiquitous addresses by corpus document frequency, not gold.
    q={a for a in q if 0<len(posts.get(a,()))<=max(1,len(mapping)//4)}
    left=set(ranking);chosen=[];seen=set();covered=set()
    for _ in range(min(K,n)):
        def bonus(j):
            if mode=="session":return Fraction(int(mapping[j][0] not in seen),4)
            return Fraction(len((addresses[j]&q)-covered),4*max(1,len(q)))
        j=max(left,key=lambda j:(utility[j]+bonus(j),utility[j],-j))
        chosen.append(j);left.remove(j);seen.add(mapping[j][0]);covered.update(addresses[j]&q)
    return chosen

def evaluate(entry,encoder,cross):
    texts,mapping,query=flatten(entry)
    t=perf_counter_ns();ranking,enc=encoder.rank(texts,query);dense_ns=perf_counter_ns()-t
    pool=ranking[:POOL];assert len(pool)==POOL
    t=perf_counter_ns();cross_rank,pairs=cross.rank(texts,query,pool);cross_ns=perf_counter_ns()-t
    assert set(cross_rank)==set(pool) and len(cross_rank)==len(pool)
    t=perf_counter_ns()
    raw=VolatileObservations();ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
    rows=raw.ordered_from();before=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    index=StructuralTrajectoryIndex();index.sync_observations(raw);snapshot=index.snapshot()
    tids={r.sequence:r.trajectory_id for r in snapshot}
    addresses,posts=address_postings(snapshot)
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=128,max_rows=64,max_seconds=120)
    init_ns=perf_counter_ns()-t
    selected={};selection_ns={}
    for a,r in (("dense",pool),("cross",cross_rank)):
        selected[a]=r[:K];selection_ns[a]=0
        for mode in ("session","address"):
            t=perf_counter_ns();key=a+"_"+mode
            selected[key]=diversify(r,mapping,addresses,posts,query,mode)
            selection_ns[key]=perf_counter_ns()-t
    witnesses={}
    for a,sel in selected.items():
        assert len(sel)==len(set(sel))==K and set(sel)<=set(pool)
        t=perf_counter_ns()
        for j in sel:
            w=nav.witnesses(tids[j]);assert w["status"]=="observed" and w["source_text"]==texts[j] and w["observation_id"]==ids[j]
        witnesses[a]=perf_counter_ns()-t
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    # Gold is first consulted here.
    gt={j for j,(si,ti,sid) in enumerate(mapping) if entry["haystack_sessions"][si][ti].get("has_answer") is True}
    gs=set(entry["answer_session_ids"]);assert gt and gs
    def score(sel):
        s=set(sel);ss={mapping[j][2] for j in s}
        return dict(turn_hit=len(gt&s),turn_total=len(gt),turn_complete=int(gt<=s),session_hit=len(gs&ss),session_total=len(gs),session_complete=int(gs<=ss))
    return dict(id_hash=id_hash(entry),question_type=entry["question_type"],records=len(texts),pool=score(pool),
        logical_memory_unchanged=True,timing=dict(dense_ns=dense_ns,cross_ns=cross_ns,core_init_ns=init_ns,document_encode_ns=enc["document_encode_ns"],query_rank_ns=enc["query_rank_ns"]),
        chunks=enc["chunks"],pairs=pairs,arms={a:{**score(s),"documents":len(s),"words":sum(len(texts[j].split()) for j in s),"distinct_sessions":len({mapping[j][0] for j in s}),"selection_ns":selection_ns[a],"witness_ns":witnesses[a]} for a,s in selected.items()})

def run(source,out,typ):
    assert typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    entries=sample(json.loads(source.read_bytes()))
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,encoder=MODEL,encoder_revision=MODEL_REV,reranker=RERANKER,reranker_revision=RERANKER_REV,
        provider_calls=0,ids={t:sorted(id_hash(r) for r in entries if r["question_type"]==t) for t in TYPES})
    out.mkdir(parents=True,exist_ok=True);(out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder();cross=Cross()
    for i,entry in enumerate(r for r in entries if r["question_type"]==typ):
        r=evaluate(entry,encoder,cross)
        (out/f"case-{i:02d}.json").write_text(json.dumps(r,sort_keys=True))
        print(json.dumps(dict(case=i,type=typ,hits={a:v["turn_hit"] for a,v in r["arms"].items()},pairs=r["pairs"]),sort_keys=True),flush=True)

def summarize(rows):
    return dict(queries=len(rows),chunks=sum(r["chunks"] for r in rows),pairs=sum(r["pairs"] for r in rows),
        pool={k:sum(r["pool"][k] for r in rows) for k in rows[0]["pool"]},
        timing={k:sum(r["timing"][k] for r in rows) for k in rows[0]["timing"]},
        arms={a:{k:sum(r["arms"][a][k] for r in rows) for k in rows[0]["arms"][a]} for a in ARMS},
        paired={a:{b:{m:dict(gain=sum(r["arms"][a][m]>r["arms"][b][m] for r in rows),loss=sum(r["arms"][a][m]<r["arms"][b][m] for r in rows),tie=sum(r["arms"][a][m]==r["arms"][b][m] for r in rows)) for m in ("turn_hit","turn_complete","session_hit","session_complete")} for b in ("dense","cross") if a!=b} for a in ARMS})

def aggregate(root,out):
    ms=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(ms)==6 and all(m==ms[0] for m in ms);m=ms[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["reranker_revision"]==RERANKER_REV and m["encoder_revision"]==MODEL_REV and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==24 and len({r["id_hash"] for r in rows})==24
    for t in TYPES:assert sorted(r["id_hash"] for r in rows if r["question_type"]==t)==m["ids"][t] and len(m["ids"][t])==4
    for r in rows:
        assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS)
        for a in r["arms"].values():
            assert a["documents"]==K
            for k in ("turn","session"):
                assert a[k+"_total"]==r["pool"][k+"_total"] and 0<=a[k+"_hit"]<=r["pool"][k+"_hit"]
                assert a[k+"_complete"]==int(a[k+"_total"]>0 and a[k+"_hit"]==a[k+"_total"])
    s=summarize(rows)
    assert (s["arms"]["dense"]["turn_hit"],s["arms"]["dense"]["turn_complete"],s["arms"]["dense"]["session_hit"],s["arms"]["dense"]["session_complete"])==(33,20,37,22)
    assert s["pool"]["turn_hit"]==s["pool"]["turn_total"]==39 and s["pool"]["turn_complete"]==24
    payload={**m,"summary":{"all":s,**{t:summarize([r for r in rows if r["question_type"]==t]) for t in TYPES}}}
    out.mkdir(parents=True,exist_ok=True);(out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
