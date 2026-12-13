"""M11.4 — Actual cold shortlist encoding and in-memory dense query cost."""
import hashlib,json,sys
from pathlib import Path
from time import perf_counter_ns
import torch
from .longmemeval_dense_gate import Encoder,MODEL,MODEL_REV,hybrid
from .longmemeval_retrieval_gate import REV,TYPES,flatten,VolatileObservations
from .longmemeval_remainder_gate import SHA256
from .longmemeval_shortlist_gate import split,id_hash,propose,fill,local_neighbors,CAP,RESERVE,SHORTS
from .dialogue_evidence_gate import Lexical,K
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex

PROTOCOL="mcn-longmemeval-actual-shortlist-v1"
ARMS=("dense_full","hybrid_full",*SHORTS)

def evaluate(entry,encoder,ordinal):
    texts,mapping,query=flatten(entry)
    t=perf_counter_ns()
    raw=VolatileObservations();ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
    rows=raw.ordered_from();index=StructuralTrajectoryIndex();index.sync_observations(raw)
    snapshot=index.snapshot();tids={r.sequence:r.trajectory_id for r in snapshot};seqs={v:k for k,v in tids.items()}
    before=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_rows=64,max_seconds=120)
    core_init_ns=perf_counter_ns()-t
    t=perf_counter_ns();lexical=Lexical(texts);ranking,_=lexical.rank(query)
    lexical_ns=perf_counter_ns()-t
    t=perf_counter_ns()
    full=fill((ranking,range(len(mapping))),len(mapping))
    cap=min(CAP,len(full));reserve=full[:RESERVE];rank={j:i for i,j in enumerate(full)}
    lex_subset=full[:cap];lex_propose_ns=perf_counter_ns()-t
    t=perf_counter_ns()
    session_subset=fill((reserve,local_neighbors(reserve,mapping,rank),full),cap)
    session_propose_ns=lex_propose_ns+perf_counter_ns()-t
    t=perf_counter_ns();shorts,struct_ns=propose(nav,lexical,ranking,query,mapping,seqs,snapshot)
    structural_propose_ns=perf_counter_ns()-t
    assert shorts["lex_short"]==lex_subset and shorts["session_short"]==session_subset
    proposal_ns={"lex_short":lex_propose_ns,"session_short":session_propose_ns,
                 "struct_short":structural_propose_ns,"struct_session_short":structural_propose_ns}
    # Execute each encoder pass independently, rotate order by case ordinal.
    candidates={"dense_full":list(range(len(texts))),**shorts}
    order=list(candidates);order=order[ordinal%len(order):]+order[:ordinal%len(order)]
    rankings={};encodings={}
    for a in order:
        subset=candidates[a]
        t=perf_counter_ns()
        local,meta=encoder.rank([texts[j] for j in subset],query)
        elapsed=perf_counter_ns()-t
        rankings[a]=[subset[j] for j in local]
        encodings[a]={**meta,"cold_ns":elapsed,"candidates":len(subset)}
    dense=rankings["dense_full"]
    t=perf_counter_ns();mixed=hybrid(ranking,dense)[:K]
    fusion_ns=perf_counter_ns()-t
    outputs={a:v[:K] for a,v in rankings.items()};outputs["hybrid_full"]=mixed
    reference={}
    for a in SHORTS:
        allowed=set(shorts[a]);filtered=[j for j in dense if j in allowed][:K]
        reference[a]=filtered
        assert set(outputs[a])<=allowed and len(outputs[a])==len(filtered)
    # Fresh navigator for raw witness checks (encoding is outside the core).
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_rows=64,max_seconds=120)
    witnesses={}
    for a,selected in outputs.items():
        assert len(selected)==len(set(selected)) and len(selected)<=K
        t=perf_counter_ns()
        for j in selected:
            w=nav.witnesses(tids[j])
            assert w["status"]=="observed" and w["source_text"]==texts[j] and w["observation_id"]==ids[j]
        witnesses[a]=perf_counter_ns()-t
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    # Official labels enter only after rankings are fixed.
    gt={j for j,(si,ti,sid) in enumerate(mapping) if entry["haystack_sessions"][si][ti].get("has_answer") is True}
    gs=set(entry["answer_session_ids"]);assert gt and gs
    def score(selected):
        sel=set(selected);sessions={mapping[j][2] for j in sel}
        return dict(turn_hit=len(gt&sel),turn_total=len(gt),turn_complete=int(gt<=sel),
                    session_hit=len(gs&sessions),session_total=len(gs),session_complete=int(gs<=sessions))
    arms={}
    for a,sel in outputs.items():
        e=encodings["dense_full" if a=="hybrid_full" else a]
        overhead=lexical_ns+fusion_ns if a=="hybrid_full" else (lexical_ns+proposal_ns[a] if a in SHORTS else 0)
        # Cold includes document encoding; warm component excludes all document
        # encoding and assumes vectors already present in RAM, not a DB test.
        arms[a]={**score(sel),"documents":len(sel),"words":sum(len(texts[j].split()) for j in sel),
                 "candidate_chunks":e["chunks"],"cold_rank_ns":e["cold_ns"]+overhead,
                 "query_rank_ns":e["query_rank_ns"],"witness_ns":witnesses[a],
                 "proposal_ns":overhead,"document_encode_ns":e["document_encode_ns"]}
        if a in SHORTS:
            ref=reference[a]
            arms[a].update(reference_turn_hit=score(ref)["turn_hit"],reference_turn_complete=score(ref)["turn_complete"],
                           identical_order=int(ref==sel),identical_set=int(set(ref)==set(sel)),overlap=len(set(ref)&set(sel)))
    return dict(id_hash=id_hash(entry),question_type=entry["question_type"],records=len(texts),
                core_init_ns=core_init_ns,logical_memory_unchanged=True,arms=arms)

def run(source,out,typ):
    assert typ in TYPES
    with source.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA256
    entries=split(json.loads(source.read_bytes()))["extension"]
    manifest=dict(protocol=PROTOCOL,revision=REV,sha256=SHA256,model=MODEL,model_revision=MODEL_REV,
                  provider_calls=0,ids={t:sorted(id_hash(r) for r in entries if r["question_type"]==t) for t in TYPES})
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.manual_seed(0);torch.use_deterministic_algorithms(True)
    encoder=Encoder()
    selected=[r for r in entries if r["question_type"]==typ]
    assert len(selected)==4
    for i,entry in enumerate(selected):
        r=evaluate(entry,encoder,i+TYPES.index(typ))
        (out/f"case-{i:02d}.json").write_text(json.dumps(r,sort_keys=True))
        print(json.dumps(dict(case=i,type=typ,hits={a:v["turn_hit"] for a,v in r["arms"].items()},cold_ns={a:v["cold_rank_ns"] for a,v in r["arms"].items()}),sort_keys=True),flush=True)

def aggregate(root,out):
    ms=[json.loads(p.read_text()) for p in sorted(root.glob("*/manifest.json"))]
    assert len(ms)==6 and all(m==ms[0] for m in ms);m=ms[0]
    assert m["protocol"]==PROTOCOL and m["sha256"]==SHA256 and m["model_revision"]==MODEL_REV and m["provider_calls"]==0
    rows=[json.loads(p.read_text()) for p in sorted(root.glob("*/case-*.json"))]
    assert len(rows)==24 and len({r["id_hash"] for r in rows})==24
    for typ in TYPES:
        assert sorted(r["id_hash"] for r in rows if r["question_type"]==typ)==m["ids"][typ] and len(m["ids"][typ])==4
    for r in rows:
        assert r["logical_memory_unchanged"] and set(r["arms"])==set(ARMS)
        for a,v in r["arms"].items():
            assert v["documents"]<=K and 0<=v["turn_hit"]<=v["turn_total"] and 0<=v["session_hit"]<=v["session_total"]
            if a in SHORTS:
                assert v["candidate_chunks"]<=r["arms"]["dense_full"]["candidate_chunks"]
                assert 0<=v["overlap"]<=v["documents"]
    def summarize(rs):
        return dict(queries=len(rs),core_init_ns=sum(r["core_init_ns"] for r in rs),
                    arms={a:{k:sum(r["arms"][a][k] for r in rs) for k in rs[0]["arms"][a]} for a in ARMS})
    summary={"all":summarize(rows),**{t:summarize([r for r in rows if r["question_type"]==t]) for t in TYPES}}
    payload={**m,"summary":summary}
    out.mkdir(parents=True,exist_ok=True)
    (out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)

if __name__=="__main__":
    if sys.argv[1]=="run":run(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=="aggregate":aggregate(Path(sys.argv[2]),Path(sys.argv[3]))
    else:raise ValueError("unknown command")
