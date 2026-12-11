"""Live R7 navigation over actual admitted revisions. Synthetic fixtures only."""
import json
import os
import random
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_association_runtime import StructuralAssociationRuntime
from memoria_resolutiva.structural_text_recall import StructuralTextRecall, structural_text_symbol
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from memoria_resolutiva.evolving_address_state_v2 import PersistentEvolvingAddressStateJournalV2
from .m1 import TextNavigator, canonical_json
from .pilot_m2 import TrackingDispatcher
from .agent import run_agent
from .live_m2 import OpenAIModel

OPERATIONS=("current","previous","change")
SCOPE="mcn-temporal"

def fixture(seed):
    rng=random.Random(seed)
    name="Nex"+format(rng.getrandbits(48),"012x")
    values=["Val"+format(rng.getrandbits(48),"012x") for _ in range(3)]
    foreign="Val"+format(rng.getrandbits(48),"012x")
    # Raw occurrence order intentionally differs from admitted revision order.
    return {"name":name,"values":values,"foreign":foreign,"raw_order":[2,0,1]}

def open_fixture(path, seed, backend):
    f=fixture(seed)
    opts={"backend":backend,"allow_fallback":False}
    raw=StructuralObservationStore(path/"raw",**opts)
    assoc=StructuralAssociationRuntime(raw,path/"assoc",**opts)
    recall=StructuralTextRecall(raw,assoc)
    obs={}
    for seq,i in enumerate(f["raw_order"]):
        obs[i]=recall.observe(f"Registro {f['name']}: {f['values'][i]}.",hierarchy_id=SCOPE,source_id="synthetic",sequence=seq).observation_id
    other=recall.observe(f"Registro {f['name']}: {f['foreign']}.",hierarchy_id="foreign",source_id="synthetic-other",sequence=0).observation_id
    runtime=PersistentStructuralTrajectoryRuntimeV2(raw,path/"traj",**opts)
    tids={t.observation_id:t.trajectory_id for t in runtime.index.snapshot()}
    addr=structural_text_symbol(f["name"])
    journal=PersistentEvolvingAddressStateJournalV2(path/"state",**opts)
    revisions=[]
    for i in range(3):
        revisions.append(journal.append(addr,hierarchy_id=SCOPE,sequence=100*(i+1),
            payload_addresses=[structural_text_symbol(f["values"][i])],
            trajectory_ids=[tids[obs[i]]],provenance_ids=[obs[i]]))
    foreign=journal.append(addr,hierarchy_id="foreign",sequence=999,
            payload_addresses=[structural_text_symbol(f["foreign"])],trajectory_ids=[tids[other]],provenance_ids=[other])
    journal=PersistentEvolvingAddressStateJournalV2(path/"state",**opts)
    assert journal.backend==backend
    assert journal.history(addr,hierarchy_id=SCOPE)==tuple(revisions)
    assert journal.history(addr,hierarchy_id="foreign")== (foreign,)
    raw=StructuralObservationStore(path/"raw",**opts)
    runtime=PersistentStructuralTrajectoryRuntimeV2(raw,path/"traj",**opts)
    assert runtime.status()["backend"]==backend and runtime.replayed_on_open==0
    return f,raw,runtime,journal,addr,revisions,obs,foreign

class TemporalDispatcher(TrackingDispatcher):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.temporal_calls=[]
    def call(self,name,args):
        out=super().call(name,args)
        if name=="temporal":
            self.temporal_calls.append({"args":args,"status":out["status"],"data":out.get("data",{})})
        return out

def question_for(f,op):
    name=f["name"]
    return {
        "current":f"Qual é o estado admitido atual de {name}? Responda somente o identificador do valor.",
        "previous":f"Qual era o estado admitido imediatamente anterior ao atual de {name}? Responda somente o identificador do valor.",
        "change":f"Na última mudança admitida de {name}, qual valor saiu e qual entrou? Responda os dois identificadores, nessa ordem, separados por vírgula.",
    }[op]

def evaluate(f,op,addr,revisions,obs,result,calls):
    required=[2] if op=="current" else [1] if op=="previous" else [1,2]
    expected=[f["values"][i] for i in required]
    answer=[v.strip().casefold() for v in result["answer"].split(",")]
    correct=result["status"]=="citation_checked" and answer==[v.casefold() for v in expected]
    citations={c["observation_id"] for c in result["citations"]}
    required_ids={obs[i] for i in required}
    evidence=required_ids<=citations
    # Require actual R7 result, not just lucky text inference; exact op or equivalent
    # history selection is not counted as requested-operation success.
    valid=[]
    for call in calls:
        c=call.get("data",{}).get("context",{})
        if call["status"]!="ok" or c.get("status")!="resolved" or c.get("operation")!=op:
            continue
        if int(c["state_address"])!=addr or c["revision_id"]!=revisions[required[-1]].revision_id:
            continue
        if set(c["provenance_ids"])!=required_ids:
            continue
        if [int(v) for v in c["payload_addresses"]]!=list(revisions[required[-1]].payload_addresses):
            continue
        if op=="change" and ([int(v) for v in c["removed_addresses"]]!=list(revisions[1].payload_addresses) or [int(v) for v in c["added_addresses"]]!=list(revisions[2].payload_addresses)):
            continue
        valid.append(c)
    return {"expected":expected,"correct":correct,"required_evidence":evidence,
            "r7_operation_verified":bool(valid),"passed":correct and evidence and bool(valid)}

def run_case(seed,op,model,backend="bdr"):
    with TemporaryDirectory() as tmp:
        f,raw,runtime,journal,addr,revisions,obs,foreign=open_fixture(Path(tmp),seed,backend)
        before=runtime.snapshot_bytes()
        rows=raw.ordered_from(0)
        index_before=journal.index_path.read_bytes()
        nav=TextNavigator(runtime.index,hierarchy_id=SCOPE,observations=rows,state_reader=journal,max_seconds=120)
        gate=TemporalDispatcher(nav,max_calls=16,max_output_bytes=32000,max_seconds=120,trace_synthetic=True)
        question=question_for(f,op)
        result=run_agent(model,gate,question,guided=True,reserve_final=True,temporal_mode=True,
                         max_rounds=6,max_calls=16,max_input_bytes=20000,max_total_input_bytes=100000)
        score=evaluate(f,op,addr,revisions,obs,result,gate.temporal_calls)
        unchanged=(before==runtime.snapshot_bytes() and rows==raw.ordered_from(0)
                   and index_before==journal.index_path.read_bytes()
                   and journal.history(addr,hierarchy_id=SCOPE)==tuple(revisions)
                   and journal.history(addr,hierarchy_id="foreign")== (foreign,))
        foreign_leak=foreign.provenance_ids[0] in gate.delivered or any(
            foreign.revision_id in canonical_json(c["data"]) for c in gate.temporal_calls)
        return {"operation":op,"seed":str(seed),"fixture":f,"question":question,
                "state_address":str(addr),"revisions":[r.revision_id for r in revisions],
                "observation_ids":{str(i):v for i,v in obs.items()},"result":result,"score":score,
                "backend":backend,"logical_memory_unchanged":unchanged,"foreign_leak":foreign_leak,
                "temporal_calls":gate.temporal_calls,"tool_trace":gate.trace,"tool_audit":gate.audit}

def main():
    key=os.getenv("OPENAI_API_KEY")
    model_name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    report={"protocol":"mcn-r7-live-v1","model":model_name,"backend":"bdr","max_provider_calls":21,"cases":[],"status":"completed"}
    if not native_bdr_available():
        report["status"]="blocked_native_bdr"
    elif not key:
        report["status"]="blocked_missing_provider_key"
    else:
        model=OpenAIModel(key,model_name)
        for op in OPERATIONS:
            item=run_case(secrets.randbits(64),op,model)
            report["cases"].append(item)
            if item["result"]["status"] in ("provider_error","usage_unavailable"):
                report["status"]="stopped_provider_or_usage"
                break
            if not item["logical_memory_unchanged"] or item["foreign_leak"]:
                report["status"]="security_gate_failed"
                break
        if model.failure:
            report["provider_failure"]=model.failure
    target=Path("benchmark-results/mcn-r7-live.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("MCN_R7_RESULT "+canonical_json(report))
    if report["status"] in ("blocked_native_bdr","security_gate_failed"):
        raise SystemExit("native/security gate failed")

if __name__=="__main__":
    main()
