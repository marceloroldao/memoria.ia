import pytest
from types import SimpleNamespace
from research.cognitive_navigator.goal_protocol_v2 import EXPLICIT,VOCABULARY,VocabularyGoalTools
from research.cognitive_navigator.goal_navigator import run_goal,INSTRUCTIONS
from research.cognitive_navigator.agent import ModelReply

class Model:
    def __init__(self,answers):self.answers=iter(answers);self.instructions=[]
    def complete(self,i,p):
        self.instructions.append(i);return ModelReply(next(self.answers),10,5)
class Tools:
    cutoff=40
    def __init__(self):self.trace=[];self.packets={}
    def call(self,n,a):
        h="p"+str(len(self.packets)+1);self.packets[h]={"data":{"status":"unresolved"}}
        return {"handle":h,**self.packets[h]}
    def finish(self,hs):
        if any(h not in self.packets for h in hs):raise ValueError()
        return [self.packets[h] for h in hs]
def test_explicit_prompt_and_unresolved_packet_selection():
    m=Model(['{"call":{"name":"property_at","args":{}}}','{"final":["p1"]}'])
    out=run_goal(m,Tools(),"test",instructions=EXPLICIT)
    assert out["status"]=="selected" and out["packets"][0]["data"]["status"]=="unresolved"
    assert all(i==EXPLICIT for i in m.instructions)
    assert EXPLICIT!=INSTRUCTIONS and "property_names_at" in VOCABULARY
def test_vocabulary_invalid_cutoff_and_args():
    t=VocabularyGoalTools("scope",40,None,None,None)
    with pytest.raises(ValueError):t.call("property_names_at",{"entity":"alpha","sequence":41})
    with pytest.raises(ValueError):t.call("property_names_at",{"entity":"alpha","sequence":10,"scope":"foreign"})
