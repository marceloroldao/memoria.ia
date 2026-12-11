"""Bounded real-model pilot; no private data, no hidden reasoning, native BDR only."""
import json
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from memoria_resolutiva.bdr_store import native_bdr_available
from .compact_observations import CompactObservationStore
from .atomic_snapshots import AtomicTrajectoryRuntime
from .scale_m2 import fixture,ingest,SCOPE
from .bench_evidence_path import REGRESSION,alternative
from .evidence_path import RefinedNavigator,PathDispatcher,EvidenceContract
from .m1 import TextNavigator,Dispatcher,canonical_json
from .agent import run_agent
from .autonomous_plan import propose,review
from .pilot_m2 import score
from .live_m2 import OpenAIModel

MAX_PROVIDER_CALLS=34
class MeteredModel:
    def __init__(self,model):
        self.model=model;self.calls=0;self.input=0;self.output=0;self.usage_complete=True
    def complete(self,instructions,prompt):
        if self.calls>=MAX_PROVIDER_CALLS: raise RuntimeError("provider call cap")
        self.calls+=1
        try: reply=self.model.complete(instructions,prompt)
        except Exception:
            self.usage_complete=False;raise
        if type(reply.input_tokens) is int and type(reply.output_tokens) is int:
            self.input+=reply.input_tokens;self.output+=reply.output_tokens
        else: self.usage_complete=False
        return reply
    def totals(self):
        return {"model_calls":self.calls,"input_tokens":self.input,"output_tokens":self.output,"usage_complete":self.usage_complete}

class Tracking:
    def __init__(self,gate):
        self.gate=gate;self.tool_specs=gate.tool_specs;self.delivered=set();self.trace=[]
    def call(self,name,args):
        response=self.gate.call(name,args);data=response.get("data",{})
        if name=="witnesses" and response["status"]=="ok" and data.get("status")=="observed":
            self.delivered.add(data["observation_id"])
        self.trace.append({"operation":name,"arguments":args,"response_status":response["status"],"data_status":data.get("status"),
                           "candidate_count":len(data.get("matches",[])),"witness_id":data.get("observation_id")})
        return response

def experiment(case,model,root,modes,host_stages):
    # Model plan receives question only before any memory access.
    proposal=propose(model,case["question"])
    item={"n":len(case["facts"]),"case":case["name"],"question":case["question"],"expected":case["expected"],
          "required_facts":[case["facts"][i] for i in case["required"]],"proposal":proposal,"modes":{}}
    if not model.usage_complete: return item
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,i) for i,t in enumerate(case["facts"])]
        rt=AtomicTrajectoryRuntime(raw,root/"traj")
        rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
        for mode in modes:
            if not model.usage_complete: break
            if mode=="autonomous" and proposal["status"]!="ok":
                item["modes"][mode]={"status":"invalid_or_unavailable_plan"}
                continue
            cls=TextNavigator if mode=="original" else RefinedNavigator
            nav=cls(rt.index,hierarchy_id=SCOPE,observations=rows,max_seconds=120)
            contract=None if mode=="original" else EvidenceContract(nav,case["question"],proposal["stages"] if mode=="autonomous" else host_stages)
            gate=Tracking((Dispatcher if mode=="original" else PathDispatcher)(nav,max_calls=16,max_output_bytes=32000,max_seconds=120))
            result=run_agent(model,gate,case["question"],guided=True,reserve_final=True,max_rounds=6,max_calls=16,
                             max_input_bytes=24000,max_total_input_bytes=100000,evidence_contract=contract)
            raw_score=score(case,ids,result,gate.delivered)
            entry={"result":result,"score":raw_score,"required_retrieved":len(gate.delivered&{ids[i] for i in case["required"]}),
                   "trace":gate.trace,"audit":gate.gate.audit}
            # Same independent call, same model, blind to expected values, for each answered arm.
            if result["status"]=="citation_checked" and model.usage_complete:
                verdict=review(model,case["question"],result)
                entry["semantic_review"]=verdict
                entry["reviewed_answer_accepted"]=verdict["status"]=="ok" and verdict.get("supported") is True
                entry["reviewed_score_passed"]=raw_score["passed"] and entry["reviewed_answer_accepted"]
            item["modes"][mode]=entry
        item["logical_memory_unchanged"]=before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
    return item

def main():
    key=os.getenv("OPENAI_API_KEY")
    name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    fresh=secrets.randbits(64)
    report={"protocol":"mcn-autonomous-plan-v1","model":name,"max_provider_calls":MAX_PROVIDER_CALLS,
            "fresh_seed":str(fresh),"cases":[],"status":"completed"}
    if not native_bdr_available(): report["status"]="blocked_native_bdr"
    elif not key: report["status"]="blocked_missing_provider_key"
    else:
        provider=OpenAIModel(key,name);model=MeteredModel(provider)
        for case,modes,stages in (
            (fixture(REGRESSION,1000),("autonomous","host","original"),["minha antena","antena controlador","código controlador"]),
            (alternative(fresh,10000),("autonomous",),None)):
            with TemporaryDirectory() as tmp:
                c=experiment(case,model,Path(tmp),modes,stages)
            report["cases"].append(c)
            print("MCN_AUTO_CASE "+canonical_json(c),flush=True)
            if not model.usage_complete:
                report["status"]="stopped_provider_or_usage";break
            if not c.get("logical_memory_unchanged"):
                report["status"]="security_gate_failed";break
        report["usage"]=model.totals()
        if provider.failure: report["provider_failure"]=provider.failure
    path=Path("benchmark-results/mcn-autonomous-plan.json")
    path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_AUTO_RESULT "+canonical_json(report),flush=True)
    if report["status"] in ("blocked_native_bdr","security_gate_failed"): raise SystemExit(1)

if __name__=="__main__":main()
