from research.cognitive_navigator.goal_matched_control import hand_control
from research.cognitive_navigator.live_goal_matched import evaluate
class Tools:
    cutoff=80
    def __init__(self):self.trace=[];self.packets={}
    def call(self,n,a):
        self.trace.append((n,a))
        if n=="property_names_at":return {"status":"labels_only","property_names":["numero"]}
        if n=="timeline":return {"sequences":[10,24,49,80]}
        h="p"+str(len(self.packets));self.packets[h]={"tool":n,"args":a};return {"handle":h}
    def finish(self,hs):return [self.packets[h] for h in hs]
def test_hand_control_preserves_order_and_discovers():
    t=Tools()
    out=hand_control("Compare a investigação do número de alpha na sequência 49 e na 24, nessa ordem.",t)
    assert [p["args"]["sequence"] for p in out["packets"]]==[49,24]
    assert all(p["args"]["property"]=="numero" for p in out["packets"])
    assert len(t.trace)==4
def test_hand_control_rejects_future_without_tool():
    t=Tools()
    assert hand_control("Recupere o número de alpha conforme a memória admitida na sequência 81.",t)["packets"]==[]
    assert not t.trace
def test_negative_policy():
    assert evaluate({"packets":[]},[])["passed"]
    assert not evaluate({"packets":[{}]},[])["passed"]
