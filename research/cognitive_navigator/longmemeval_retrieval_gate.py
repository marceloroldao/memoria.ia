"""M11.0: external LongMemEval retrieval-only pilot, no provider or gold in selection."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter_ns
from memoria_resolutiva.structural_observation import (
    StructuralObservationStore, STRUCTURAL_OBSERVATION_FORMAT, _normalize_event,
)
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator
from .dialogue_evidence_gate import Lexical,K,select
from .dialogue_anchor_gate import anchored,ARMS
from .dialogue_region_gate import address_postings,region,REGIONS

REV="98d7416c24c778c2fee6e6f3006e7a073259d48f"
TYPES=("single-session-user","single-session-assistant","single-session-preference",
       "temporal-reasoning","knowledge-update","multi-session")
OUTPUTS=(*ARMS,"plain_temporal",*REGIONS)
PER_TYPE=4

class VolatileObservations:
    """Research adapter for canonical raw envelopes, deliberately not persistence."""
    def __init__(self):self.rows=[];self.ids=set()
    def append(self,event,*,provenance=None):
        event=_normalize_event(event)
        oid=StructuralObservationStore.observation_id(event)
        assert oid not in self.ids
        row=dict(format=STRUCTURAL_OBSERVATION_FORMAT,observation_id=oid,event=event,
                 provenance=provenance or {},semantic_projection=False)
        self.rows.append(row);self.ids.add(oid)
        return row,False
    def ordered_from(self,offset=0):return tuple(self.rows[offset:])

def choose(data):
    assert len(data)==500
    assert len({r["question_id"] for r in data})==500
    chosen=[]
    for typ in TYPES:
        rows=[r for r in data if r["question_type"]==typ and not r["question_id"].endswith("_abs")]
        rows.sort(key=lambda r:hashlib.sha256(("mcn-m11-v1:"+r["question_id"]).encode()).hexdigest())
        assert len(rows)>=PER_TYPE
        chosen.extend(rows[:PER_TYPE])
    return chosen

def flatten(entry):
    # Only observable history fields; never use answer labels to build the index.
    sessions=entry["haystack_sessions"]; dates=entry["haystack_dates"]; ids=entry["haystack_session_ids"]
    assert len(sessions)==len(dates)==len(ids)
    texts=[]; mapping=[]
    for si,(date,sid,turns) in enumerate(zip(dates,ids,sessions)):
        for ti,turn in enumerate(turns):
            role=turn["role"];content=turn["content"]
            assert role in ("user","assistant") and isinstance(content,str)
            texts.append(f"Session date: {date}. Speaker: {role}.\n{content}")
            mapping.append((si,ti,sid))
    assert texts
    query=f"Question date: {entry['question_date']}.\n{entry['question']}"
    return texts,mapping,query

def retrieve(texts,query):
    t=perf_counter_ns();raw=VolatileObservations()
    ids=[ingest(raw,text,i) for i,text in enumerate(texts)]
    rows=raw.ordered_from()
    index=StructuralTrajectoryIndex();index.sync_observations(raw)
    snapshot=index.snapshot();before=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    tids={r.sequence:r.trajectory_id for r in snapshot};seqs={v:k for k,v in tids.items()}
    assert len(tids)==len(texts)
    lex=Lexical(texts);addresses,posts=address_postings(snapshot)
    nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_rows=64,max_seconds=120)
    init_ns=perf_counter_ns()-t
    lists={};diags={};times={};ops={}
    for a in ARMS:
        t=perf_counter_ns();lists[a],diags[a]=anchored(nav,lex,query,a,seqs)
        times[a]=perf_counter_ns()-t;ops[a]=diags[a]["operations"]
    t=perf_counter_ns()
    lists["plain_temporal"],ops["plain_temporal"]=select(nav,lex,query,"temporal",tids,seqs)
    times["plain_temporal"]=perf_counter_ns()-t
    # Same exposed M10.4 pool, do not add the plain temporal arm to it.
    pool=set().union(*(lists[a] for a in ARMS),*(d["expanded"]+d["anchors"] for d in diags.values()))
    anchors=sorted(set().union(*(d["anchors"] for d in diags.values())))
    t=perf_counter_ns();_,scores=lex.rank(query)
    pool_ns=sum(times[a] for a in ARMS)+perf_counter_ns()-t
    pool_ops=sum(ops[a] for a in ARMS)
    for a in REGIONS:
        t=perf_counter_ns()
        lists[a],_=region(pool,anchors,diags["bm25"]["seed4"],scores,addresses,posts,a)
        times[a]=pool_ns+perf_counter_ns()-t;ops[a]=pool_ops
    metrics={}
    for a in OUTPUTS:
        selected=lists[a]
        assert len(selected)==len(set(selected)) and len(selected)<=K
        t=perf_counter_ns()
        for j in selected:
            w=nav.witnesses(tids[j])
            assert w["status"]=="observed" and w["source_text"]==texts[j] and w["observation_id"]==ids[j]
        metrics[a]=dict(selection_ns=times[a],witness_ns=perf_counter_ns()-t,operations=ops[a]+len(selected),
                        documents=len(selected),words=sum(len(texts[j].split()) for j in selected))
    assert index.snapshot()==snapshot and hashlib.sha256(json.dumps(raw.ordered_from(),sort_keys=True).encode()).hexdigest()==before
    return lists,pool,metrics,init_ns

def evaluate(entry):
    texts,mapping,query=flatten(entry)
    lists,pool,metrics,init_ns=retrieve(texts,query)
    # Official evidence labels consulted only after all methods have returned.
    gold_sessions=set(entry["answer_session_ids"])
    gold_turns={j for j,(si,ti,sid) in enumerate(mapping) if entry["haystack_sessions"][si][ti].get("has_answer") is True}
    known_sessions={sid for _,_,sid in mapping}
    assert gold_sessions<=known_sessions
    def score(selected):
        selected=set(selected)
        sessions={mapping[j][2] for j in selected}
        return dict(turn_hit=len(gold_turns&selected),turn_total=len(gold_turns),
                    session_hit=len(gold_sessions&sessions),session_total=len(gold_sessions),
                    turn_complete=int(bool(gold_turns) and gold_turns<=selected),
                    session_complete=int(bool(gold_sessions) and gold_sessions<=sessions))
    return dict(id_hash=hashlib.sha256(entry["question_id"].encode()).hexdigest(),
                question_type=entry["question_type"],records=len(texts),sessions=len(known_sessions),init_ns=init_ns,
                logical_memory_unchanged=True,pool_size=len(pool),pool=score(pool),
                arms={a:{**metrics[a],**score(lists[a])} for a in OUTPUTS})

def main():
    source=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
    with source.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
    data=json.loads(source.read_bytes());chosen=choose(data)
    (out/"manifest.json").write_text(json.dumps(dict(revision=REV,sha256=digest,source_bytes=source.stat().st_size,
        planned=24,question_id_hashes=[hashlib.sha256(r["question_id"].encode()).hexdigest() for r in chosen],
        provider_calls=0),sort_keys=True))
    results=[]
    for i,entry in enumerate(chosen):
        result=evaluate(entry);results.append(result)
        (out/f"case-{i:02d}.json").write_text(json.dumps(result,sort_keys=True))
        print(json.dumps(dict(case=i,question_type=result["question_type"],records=result["records"],
             turn_total=result["pool"]["turn_total"],session_total=result["pool"]["session_total"],
             session_complete={a:v["session_complete"] for a,v in result["arms"].items()}),sort_keys=True),flush=True)
    assert len(results)==24 and Counter(r["question_type"] for r in results)==dict.fromkeys(TYPES,PER_TYPE)
    summary={}
    for group in ("all",*TYPES):
        rows=[r for r in results if group=="all" or r["question_type"]==group]
        summary[group]={"queries":len(rows),"labeled_turn_queries":sum(r["pool"]["turn_total"]>0 for r in rows),
          "labeled_session_queries":sum(r["pool"]["session_total"]>0 for r in rows),
          "pool":{k:sum(r["pool"][k] for r in rows) for k in rows[0]["pool"]},
          "arms":{a:{k:sum(r["arms"][a][k] for r in rows) for k in rows[0]["arms"][a]} for a in OUTPUTS}}
    payload=dict(protocol="mcn-longmemeval-retrieval-v1",revision=REV,sha256=digest,provider_calls=0,summary=summary)
    (out/"summary.json").write_text(json.dumps(payload,sort_keys=True))
    print(json.dumps(payload,sort_keys=True),flush=True)
if __name__=="__main__":main()
