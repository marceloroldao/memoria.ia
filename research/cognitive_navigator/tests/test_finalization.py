import json
from research.cognitive_navigator.agent import run_agent, ModelReply
from research.cognitive_navigator.finalize_m2 import new_case

class Gate:
    def __init__(self): self.calls=[]
    def call(self,name,args):
        self.calls.append(name)
        return {"status":"ok","data":{"status":"observed","trajectory_id":"t","observation_id":"o","source_text":"Cor azul"}}

class Model:
    def __init__(self, final=None):
        self.states=[]
        self.final=final if final is not None else {"final":{"status":"answered","answer":"azul","citations":[{"observation_id":"o","quote":"azul"}]}}
    def complete(self,instructions,prompt):
        state=json.loads(prompt)
        self.states.append(state)
        action=self.final if state.get("phase")=="final_only" else {"calls":[{"name":"witnesses","args":{"trajectory_id":"t"}}]}
        return ModelReply(json.dumps(action),10,10)

def test_exact_boundary_reserves_final_call():
    m=Model(); g=Gate()
    out=run_agent(m,g,"Cor?",max_rounds=1,max_calls=1,reserve_final=True)
    assert out["status"]=="citation_checked"
    assert out["metrics"]["model_calls"]==2 and out["metrics"]["finalization_calls"]==1
    assert g.calls==["witnesses"]
    assert m.states[-1]["witnesses"]==[{"observation_id":"o","source_text":"Cor azul"}]
    assert "tool_history" not in m.states[-1]

def test_finalization_cannot_execute_tools_or_invent_citations():
    g=Gate()
    m=Model({"calls":[{"name":"witnesses","args":{"trajectory_id":"bad"}}]})
    out=run_agent(m,g,"Cor?",max_rounds=1,reserve_final=True)
    assert out["status"]=="finalization_invalid_action" and len(g.calls)==1
    m=Model({"final":{"status":"answered","answer":"verde","citations":[{"observation_id":"o","quote":"verde"}]}})
    assert run_agent(m,Gate(),"Cor?",max_rounds=1,reserve_final=True)["status"]=="unsupported_answer"

def test_tool_budget_finalizes_early_and_total_token_budget_still_applies():
    m=Model();g=Gate()
    out=run_agent(m,g,"Cor?",max_rounds=6,max_calls=1,reserve_final=True)
    assert out["status"]=="citation_checked" and len(m.states)==2 and len(g.calls)==1
    assert m.states[-1]["reason"]=="tool_limit"
    m=Model()
    assert run_agent(m,Gate(),"Cor?",max_rounds=1,max_tokens=25,reserve_final=True)["status"]=="budget_exhausted"

def test_new_fixture():
    assert new_case(12)==new_case(12)
    assert new_case(12)!=new_case(13)
    assert new_case(12)["expected"] not in new_case(12)["question"]
