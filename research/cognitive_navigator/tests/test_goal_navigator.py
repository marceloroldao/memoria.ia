from research.cognitive_navigator.goal_navigator import run_goal
from research.cognitive_navigator.agent import ModelReply
class Model:
    def __init__(self,answers):self.answers=iter(answers)
    def complete(self,i,p):return ModelReply(next(self.answers),10,5)
class Tools:
    cutoff=40
    def __init__(self):self.trace=[];self.packets={}
    def call(self,n,a):
        if n!="identity_at":raise ValueError()
        self.packets["p1"]={"tool":n,"args":a};self.trace.append(n);return {"handle":"p1"}
    def finish(self,hs):
        if any(h not in self.packets for h in hs):raise ValueError()
        return [self.packets[h] for h in hs]
def test_observable_tool_selection():
    t=Tools();m=Model(['{"call":{"name":"identity_at","args":{"entity":"x","sequence":10}}}','{"final":["p1"]}'])
    out=run_goal(m,t,"test");assert out["status"]=="selected" and out["metrics"]["calls"]==2
def test_fabricated_handle_and_mutation_rejected():
    assert run_goal(Model(['{"final":["fake"]}']),Tools(),"test")["status"]=="rejected_action"
    assert run_goal(Model(['{"call":{"name":"publish","args":{}}}']),Tools(),"test")["status"]=="rejected_action"
