import json
import pytest
from research.cognitive_navigator.autonomous_plan import propose,validate_plan,review
from research.cognitive_navigator.agent import ModelReply
from research.cognitive_navigator.live_autonomous_plan import MeteredModel,MAX_PROVIDER_CALLS

Q="Qual é o código do controlador da minha antena?"
class Fake:
    def __init__(self,value): self.value=value;self.inputs=[]
    def complete(self,instructions,prompt):
        self.inputs.append(json.loads(prompt))
        return ModelReply(json.dumps(self.value),10,5)

def test_question_only_frozen_terms():
    m=Fake({"stages":["minha antena","antena controlador","código controlador"]})
    p=propose(m,Q)
    assert p["status"]=="ok" and m.inputs==[{"question":Q}]
    assert p["stages"]==["minha antena","antena controlador","código controlador"]
    for bad in ({"stages":["minha antena","inventado"]},{"stages":["antena","Antena"]},{"stages":["antena"]}):
        with pytest.raises(ValueError): validate_plan(Q,bad)

def test_reviewer_receives_only_proposed_answer_and_citations():
    m=Fake({"supported":False})
    result={"answer":"Beta","citations":[{"observation_id":"id","quote":"O código do controlador Beta é Gamma."}]}
    assert review(m,Q,result)["supported"] is False
    assert m.inputs==[{"question":Q,**result}]
    assert review(Fake({"supported":"false"}),Q,result)["status"]=="invalid_model_output"

def test_global_call_cap():
    m=MeteredModel(Fake({"supported":True}))
    for _ in range(MAX_PROVIDER_CALLS): m.complete("i","{}")
    with pytest.raises(RuntimeError,match="cap"):m.complete("i","{}")
    assert m.totals()["model_calls"]==MAX_PROVIDER_CALLS
