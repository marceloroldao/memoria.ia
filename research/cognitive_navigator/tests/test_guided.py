import json
from research.cognitive_navigator.agent import ModelReply,run_agent
from research.cognitive_navigator.guided_m2 import holdout
from research.cognitive_navigator.pilot_m2 import run_case,cases

class Repeater:
    def __init__(self): self.calls=0; self.states=[]
    def complete(self,instructions,prompt):
        self.calls+=1
        self.states.append(json.loads(prompt))
        return ModelReply(json.dumps({"calls":[{"name":"locate_text","args":{"fragment":"bicicleta"}}]}),100,20)

def test_duplicate_search_and_stalled_real_core():
    model=Repeater()
    out=run_case(cases(123)[0],model,guided=True)
    assert out["result"]["status"]=="navigation_stalled"
    assert out["result"]["metrics"]["duplicate_searches"]==3
    assert len(out["tool_audit"])==1
    assert len(model.states[1]["unread_candidates"])==1
    assert out["tool_trace"][0]["candidate_count"]==1
    assert out["logical_memory_unchanged"]

def test_holdout_reproducible_and_different_domain():
    assert holdout(8)==holdout(8)
    assert holdout(8)!=holdout(9)
    assert holdout(8)["expected"] not in holdout(8)["question"]
