"""Offline scripted regression of missing-link failures and unseen structures.

Script is a test double, not an autonomous model. Host-supplied stage contracts
and explicit actions test the tools independently from LLM interpretation.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import random
from memoria_resolutiva.bdr_store import native_bdr_available
from .compact_observations import CompactObservationStore
from .atomic_snapshots import AtomicTrajectoryRuntime
from .scale_m2 import fixture,ingest,SCOPE
from .evidence_path import RefinedNavigator,PathDispatcher,EvidenceContract
from .agent import ModelReply,run_agent
from .pilot_m2 import score

REGRESSION=16557877504177175197
FRESH=918253691
def alternative(seed,n):
    rng=random.Random(seed)
    a,b,v=["Id"+format(rng.getrandbits(48),"012x") for _ in range(3)]
    facts=[f"Meu microscópio possui etiqueta {a}.",f"O microscópio {a} está instalado no laboratório {b}.",f"A senha do laboratório {b} é {v}."]
    noise=[f"O microscópio Extra{i} está instalado no laboratório Lab{i}." for i in range(12)]
    noise += [f"A senha do laboratório Lab{i} é Sen{i}." for i in range(12)]
    noise += [f"Registro item{i} referência lote{i}." for i in range(n-27)]
    texts=facts+noise;rng.shuffle(texts)
    return {"name":"alternative","facts":texts,"question":"Qual é a senha do laboratório onde está instalado meu microscópio?",
            "expected":v,"status":"answered","required":[texts.index(t) for t in facts]}

class Script:
    """Deterministic fixture policy. Reads only tool results; no answer or IDs supplied."""
    def __init__(self,fragments,mode="complete"):
        self.fragments=fragments
        self.mode=mode
        self.calls=0
    def complete(self,instructions,prompt):
        state=json.loads(prompt);history=state.get("tool_history",[])
        self.calls+=1
        witnessed=[x["result"]["data"] for x in history if x["call"]["name"]=="witnesses" and x["result"].get("data",{}).get("status")=="observed"]
        if state.get("phase")=="final_only":
            witnessed=state["witnesses"]
        if len(witnessed)==3 or (len(witnessed)==2 and self.mode=="premature"):
            final={"status":"answered","answer":witnessed[-1]["source_text"].rstrip(".").split()[-1],
                   "citations":[{"observation_id":w["observation_id"],"quote":w["source_text"]} for w in witnessed]}
            action={"final":final}
        elif state.get("phase")=="final_only":
            action={"final":{"status":"unresolved","answer":"","citations":[]}}
        elif not history or history[-1]["call"]["name"]=="witnesses":
            i=len(witnessed)
            fragment=self.fragments[i]
            if i: fragment+=" "+witnessed[-1]["source_text"].rstrip(".").split()[-1]
            action={"calls":[{"name":"refine_text","args":{"fragment":fragment}}]}
        else:
            matches=history[-1]["result"].get("data",{}).get("matches",[])
            assert len(matches)==1,"fixture requires unique refined candidate"
            action={"calls":[{"name":"witnesses","args":{"trajectory_id":matches[0]["trajectory_id"]}}]}
        # Artificial counts for controller execution, never actual provider usage.
        return ModelReply(json.dumps(action),0,0)

def evaluate(case,fragments,root):
    t=monotonic()
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,text,i) for i,text in enumerate(case["facts"])]
        runtime=AtomicTrajectoryRuntime(raw,root/"traj")
        rows=raw.ordered_from(0);before=runtime.snapshot_bytes();seq=raw.last_sequence
        outputs={}
        for mode in ("complete","premature"):
            nav=RefinedNavigator(runtime.index,hierarchy_id=SCOPE,observations=rows,max_seconds=120)
            contract=EvidenceContract(nav,case["question"],fragments)
            gate=PathDispatcher(nav,max_calls=16,max_output_bytes=32000,max_seconds=120)
            model=Script(fragments,mode)
            result=run_agent(model,gate,case["question"],guided=True,reserve_final=True,max_rounds=6,evidence_contract=contract)
            outputs[mode]={"result":result,"score":score(case,ids,result,set()),"script_calls":model.calls,
                           "tool_audit":gate.audit}
        assert before==runtime.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
        assert outputs["complete"]["score"]["passed"], outputs["complete"]
        assert outputs["premature"]["result"]["status"]=="unresolved"
        assert outputs["premature"]["result"]["metrics"]["evidence_path"]["reason"]=="missing_or_extra_stage"
        return {"n":len(rows),"case":case["name"],"expected":case["expected"],"modes":outputs,"logical_memory_unchanged":True,
                "elapsed_ms":(monotonic()-t)*1000}

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-evidence-path-offline-v1","provider_calls":0,"cases":[]}
    for n,case,fragments in (
        (100,fixture(REGRESSION,100),["minha antena","antena controlador","código controlador"]),
        (1000,fixture(REGRESSION,1000),["minha antena","antena controlador","código controlador"]),
        (10000,alternative(FRESH,10000),["meu microscópio","microscópio laboratório","senha laboratório"])):
        with TemporaryDirectory() as tmp:
            item=evaluate(case,fragments,Path(tmp));report["cases"].append(item)
            print("MCN_PATH_CASE "+json.dumps(item,separators=(",",":")),flush=True)
    path=Path("benchmark-results/mcn-evidence-path.json")
    path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report,indent=2)+"\n")
    print("MCN_PATH_RESULT "+json.dumps(report,separators=(",",":")),flush=True)

if __name__=="__main__":main()
