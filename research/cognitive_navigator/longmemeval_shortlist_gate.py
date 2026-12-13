"""M11.3: counterfactual equal-size semantic shortlist attribution."""
import hashlib,json,sys
from pathlib import Path
from time import perf_counter_ns
import torch
from .longmemeval_dense_gate import Encoder,MODEL,MODEL_REV,hybrid
from .longmemeval_retrieval_gate import REV,TYPES,choose,flatten,VolatileObservations
from .longmemeval_remainder_gate import SHA256
from .dialogue_evidence_gate import Lexical,K
from .dialogue_anchor_gate import anchored,ARMS as FROZEN_ARMS
from .dialogue_region_gate import address_postings,region
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex

CAP=48
RESERVE=24
ARMS=("bm25","dense_full","hybrid_full","lex_short","session_short","struct_short","struct_session_short")
SHORTS=ARMS[3:]
PROTOCOL="mcn-longmemeval-shortlist-v1"

def id_hash(row):
    return hashlib.sha256(row["question_id"].encode()).hexdigest()

def split(data):
    pilot=choose(data); used={id_hash(r) for r in pilot}
    remainder=[]
    for typ in TYPES:
        eligible=[r for r in data if r["question_type"]==typ and not r["question_id"].endswith("_abs") and id_hash(r) not in used]
        eligible.sort(key=lambda r:hashlib.sha256(("mcn-m11.3:"+r["question_id"]).encode()).hexdigest())
        assert len(eligible)>=4
        remainder.extend(eligible[:4])
    assert len({id_hash(r) for r in pilot+remainder})==48
    return {"pilot":pilot,"extension":remainder}

def fill(parts,cap):
    return list(dict.fromkeys(j for part in parts for j in part))[:cap]

def local_neighbors(roots,mapping,rank):
    candidates={}
    for i in roots:
        for delta in (-1,1,-2,2):
            j=i+delta
            if 0<=j<len(mapping) and mapping[i][0]==mapping[j][0]:
                candidates[j]=min(candidates.get(j,100),(abs(delta)))
    return sorted(candidates,key=lambda j:(candidates[j],rank.get(j,10**9),j))

def propose(nav,lexical,ranking,query,mapping,seqs,snapshot):
    # Inputs contain no labels, answer text, or question type.
    # For short lexical rankings use deterministic chronological backfill.
    full=fill((ranking,range(len(mapping))),len(mapping))
    cap=min(CAP,len(full)); reserve=full[:RESERVE]
    rank={j:i for i,j in enumerate(full)}
    lists={"lex_short":full[:cap],"session_short":fill((reserve,local_neighbors(reserve,mapping,rank),full),cap)}
    frozen={};diags={}
    t=perf_counter_ns()
    for a in FROZEN_ARMS:
        frozen[a],diags[a]=anchored(nav,lexical,query,a,seqs)
    pool=set().union(*(frozen[a] for a in FROZEN_ARMS),*(d["expanded"]+d["anchors"] for d in diags.values()))
    anchors=sorted(set().union(*(d["anchors"] for d in diags.values())))
    addresses,posts=address_postings(snapshot)
    _,scores=lexical.rank(query)
    bridged,_=region(pool,anchors,diags["bm25"]["seed4"],scores,addresses,posts,"bridge_region")
    combined,_=region(pool,anchors,diags["bm25"]["seed4"],scores,addresses,posts,"combined_region")
    # Fixed allocation, not tuned on gold. Region paths and frozen expansion
    # lists propose candidates, but only semantic ranking selects final turns.
    structural=fill((bridged,combined,frozen["anchor_bridge"],frozen["old_combined"]),CAP)
    lists["struct_short"]=fill((reserve,structural,full),cap)
    lists["struct_session_short"]=fill((reserve,structural[:12],local_neighbors(reserve,mapping,rank),full),cap)
    for v in lists.values():
        assert len(v)==len(set(v))==cap and v[:len(reserve)]==reserve
    return lists,perf_counter_ns()-t

def evaluate(entry,encoder):
    texts,mapping,query=flatten(entry)
    raw=VolatileObservations();ids=[ingest(raw,t,i) for i,t in enumerate(texts)]
    rows=raw.ordered_from();index=StructuralTrajectoryIndex();index.sync_observations(raw)
    snapshot=index.snapshot();tids={r.sequence:r.trajectory_id for r in snapshot};seqs={v:k for k,v in tids.items()}
    before=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    lexical=Lexical(texts);ranking,_=lexical.rank(query)
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_rows=64,max_seconds=120)
    t=perf_counter_ns();shorts,struct_ns=propose(nav,lexical,ranking,query,mapping,seqs,snapshot)
    propose_ns=perf_counter_ns()-t
    # Only one actual encoding pass. Filtering full rankings estimates the
    # counterfactual subset retrieval; it does not measure shortlist latency.
    dense,enc=encoder.rank(texts,query)
    chunk_counts=[len(encoder.chunks(t)) for t in texts]
    assert sum(chunk_counts)==enc["chunks"]
    outputs={"bm25":ranking[:K],"dense_full":dense[:K],"hybrid_full":hybrid(ranking,dense)[:K]}
    for a,subset in shorts.items():
        allowed=set(subset)
        outputs[a]=[j for j in dense if j in allowed][:K]
        assert set(outputs[a])<=allowed
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_rows=64,max_seconds=120)
    for a,selected in outputs.items():
        assert len(selected)==len(set(selected)) and len(selected)<=K
        for j in selected:
            w=nav.witnesses(tids[j])
            assert w["status"]=="observed" and w["source_text"]==texts[j] and w["observation_id"]==ids[j]
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    # Consult official labels only after all outputs are fixed.
    gt={j for j,(si,ti,sid) in enumerate(mapping) if entry["haystack_sessions"][si][ti].get("has_answer") is True}
    gs=set(entry["answer_session_ids"]);assert gt and gs
    def score(selected):
        sel=set(selected);sessions={mapping[j][2] for j in sel}
        return dict(turn_hit=len(gt&sel),turn_total=len(gt),turn_complete=int(gt<=sel),
            session_hit=len(gs&sessions),session_total=len(gs),session_complete=int(gs<=sessions))
    return dict(id_hash=id_hash(entry),question_type=entry["question_type"],records=len(texts),full_chunks=sum(chunk_counts),
        actual_encoder=enc,propose_ns=propose_ns,structural_propose_ns=struct_ns,logical_memory_unchanged=True,
        arms={a:{**score(sel),"documents":len(sel),"words":sum(len(texts[j].split()) for j in sel)} for a,sel in outputs.items()},
        shortlists={a:{**score(sel),"candidates":len(sel),"chunks":sum(chunk_counts[j] for j in sel)} for a,sel in shorts.items()})

def run(source,out,typ):
    assert typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    splits=split(json.loads(source.read_bytes()))
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,model=MODEL,model_revision=MODEL_REV,provider_calls=0,
        ids={g:{t:sorted(id_hash(r) for r in rows if r["question_type"]==t) for t in TYPES} for g,rows in splits.items()})
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder()
    for group,rows in splits.items():
        selected=[r for r in rows if r["question_type"]==typ]
        assert len(selected)==4
        for i,entry in enumerate(selected):
            r=evaluate(entry,encoder);r["group"]=group
            (out/f"case-{group}-{i:02d}.json").write_text(json.dumps(r,sort_keys=True))
            print(json.dumps(dict(group=group,type=typ,case=i,turn_hits={a:v["turn_hit"] for a,v in r["arms"].items()},full_chunks=r["full_chunks"]),sort_keys=True),flush=True)

def aggregate(root,out):
    ms=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(ms)==6 and all(m==ms[0] for m in ms);m=ms[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["model_revision"]==MODEL_REV and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==48 and len({r["id_hash"] for r in rows})==48
    for g in ("pilot","extension"):
        for t in TYPES:
            assert sorted(r["id_hash"] for r in rows if r["group"]==g and r["question_type"]==t)==m["ids"][g][t] and len(m["ids"][g][t])==4
    for r in rows:
        assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS) and set(r["shortlists"])==set(SHORTS)
        for a,s in r["shortlists"].items():
            assert s["candidates"]==min(CAP,r["records"]) and s["chunks"]<=r["full_chunks"]
            assert r["arms"][a]["turn_hit"]<=s["turn_hit"] and r["arms"][a]["session_hit"]<=s["session_hit"]
        assert all(v["documents"]<=K for v in r["arms"].values())
    def summarize(rs):
        return dict(queries=len(rs),full_chunks=sum(r["full_chunks"] for r in rs),
            actual_encoding_ns=sum(r["actual_encoder"]["document_encode_ns"] for r in rs),
            propose_ns=sum(r["propose_ns"] for r in rs),structural_propose_ns=sum(r["structural_propose_ns"] for r in rs),
            arms={a:{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a]} for a in ARMS},
            shortlists={a:{k:sum(r["shortlists"][a][k] for r in rs) for k in rs[0]["shortlists"][a]} for a in SHORTS})
    summary={g:summarize([r for r in rows if r["group"]==g]) for g in ("pilot","extension")}
    for a,expected in (("bm25",(30,16)),("dense_full",(37,21)),("hybrid_full",(38,22))):
        x=summary["pilot"]["arms"][a];assert (x["turn_hit"],x["turn_complete"])==expected
    payload={**m,"summary":summary,"by_type":{g:{t:summarize([r for r in rows if r["group"]==g and r["question_type"]==t]) for t in TYPES} for g in ("pilot","extension")}}
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
