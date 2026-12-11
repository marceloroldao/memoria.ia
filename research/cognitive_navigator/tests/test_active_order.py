import pytest
from research.cognitive_navigator.active_order_learning import information,acquire
from research.cognitive_navigator.induced_order_operators import OPERATORS

def q(i,a,b):
    return {"id":i,"question":f"Compare a investigação do peso de alpha na sequência {a} e na {b}, rótulo.","cutoff":100}
def obs(a,b,out):
    return {"modifier":"rótulo","inputs":[a,b],"output":out,"origin":"test"}
def test_information_partition():
    h=[["position",[1,0]],["ascending",[1,0]]]
    assert information(h,[10,20])==0
    assert information(h,[20,10])==1
def test_active_selects_discriminating_experience():
    first=obs(10,20,[20,10])
    pool=[q("same",1,9),q("different",40,30)]
    seen=[]
    def teacher(k):
        seen.append(k);return obs(40,30,[30,40])
    r=acquire([first],pool,teacher,budget=1)
    assert seen==["different"] and r["library"]["programs"][0]["status"]=="unique"
def test_unavailable_and_wrong_coordinate_do_not_update():
    first=obs(10,20,[20,10])
    pool=[q("a",40,30),q("b",90,80)]
    r=acquire([first],pool,lambda k:None if k=="a" else obs(1,2,[2,1]),budget=2)
    assert r["observations"]==[first] and len(r["events"])==2
def test_contradictory_validated_teacher_quarantined():
    first=obs(10,20,[20,10])
    r=acquire([first],[q("a",40,30)],lambda _:obs(40,30,[30]),budget=1)
    assert r["library"]["programs"][0]["status"]=="conflict"
    assert r["events"][0]["realized_bits"] is None
def test_planner_cannot_receive_answer_fields():
    with pytest.raises(ValueError):acquire([], [{**q("a",10,20),"goals":[]}],lambda _:None)
