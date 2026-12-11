"""Scripted model doubles verify controller contracts ONLY, not model intelligence."""
from types import SimpleNamespace
from research.cognitive_navigator.agent import run_agent, ModelReply
from research.cognitive_navigator.live_m2 import experiment
import json

class Script:
    def __init__(self,*actions): self.actions=iter(actions)
    def complete(self,instructions,prompt):
        return ModelReply(json.dumps(next(self.actions)),100,20)

class Gate:
    def __init__(self): self.calls=[]
    def call(self,name,args):
        self.calls.append((name,args))
        if name=="witnesses":
            return {"status":"ok","data":{"status":"observed","observation_id":"obs:1","source_text":"Ziv era azul"}}
        return {"status":"rejected"}

def call(name,args): return {"calls":[{"name":name,"args":args}]}
def final(quote="azul",oid="obs:1"): return {"final":{"status":"answered","answer":"azul","citations":[{"observation_id":oid,"quote":quote}]}}

def test_citations_must_have_been_delivered():
    gate=Gate()
    assert run_agent(Script(final()),gate,"cor?")["status"]=="unsupported_answer"
    result=run_agent(Script(call("witnesses",{"trajectory_id":"t"}),final()),gate,"cor?")
    assert result["status"]=="citation_checked" and result["metrics"]["model_calls"]==2
    assert run_agent(Script(call("witnesses",{"trajectory_id":"t"}),final("verde")),Gate(),"cor?")["status"]=="unsupported_answer"

def test_budgets_and_invalid_output():
    assert run_agent(Script(call("locate",{})),Gate(),"x",max_rounds=1)["status"]=="budget_exhausted"
    assert run_agent(Script({"thought":"not accepted"}),Gate(),"x")["status"]=="invalid_model_output"
    assert run_agent(Script(final()),Gate(),"x",max_tokens=1)["status"]=="budget_exhausted"

def test_abstention_and_no_usage():
    result=run_agent(Script({"final":{"status":"unresolved","answer":"","citations":[]}}),Gate(),"x")
    assert result["status"]=="unresolved"
    model=SimpleNamespace(complete=lambda *_: ModelReply("{}",None,None))
    assert run_agent(model,Gate(),"x")["status"]=="usage_unavailable"

def test_synthetic_fixture_real_core_abstention_is_not_success():
    model=Script({"final":{"status":"unresolved","answer":"","citations":[]}})
    report=experiment(model)
    assert report["logical_memory_unchanged"] and not report["correct"]
