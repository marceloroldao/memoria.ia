import copy
import pytest
from research.cognitive_navigator.induced_order_operators import compile_operators,InducedOrderRouter,apply

def e(a,b,out,modifier="termo inédito"):
    return {"modifier":modifier,"inputs":[a,b],"output":out,"origin":"test"}
def test_ambiguous_then_unique_without_meaning_dictionary():
    a=e(10,20,[20,10]);b=e(40,30,[30,40])
    before=compile_operators([a])["programs"][0]
    assert before["status"]=="ambiguous" and len(before["hypotheses"])==2
    after=compile_operators([a,b])["programs"][0]
    assert after["status"]=="unique"
    assert apply(after["hypotheses"][0],[71,9])==[9,71]
def test_repeated_same_orientation_does_not_identify_operator():
    p=compile_operators([e(10,20,[10]),e(1,80,[1])])["programs"][0]
    assert p["status"]=="ambiguous" and len(p["hypotheses"])==2
def test_contradictory_demonstrations_quarantined():
    rows=[e(10,20,[20,10]),e(40,30,[30,40]),e(5,8,[5,8])]
    lib=compile_operators(rows)
    assert lib["programs"][0]["status"]=="conflict"
    router=InducedOrderRouter(lib,rows,host_approved=True)
    class T:cutoff=100;trace=[]
    q="Compare a investigação do peso de alpha na sequência 10 e na 20, termo inédito."
    assert router.run(q,T())["reason"]=="operator_conflict"
    assert not T.trace
def test_reject_invalid_coordinates_and_mutated_library():
    with pytest.raises(ValueError):compile_operators([e(10,10,[10])])
    with pytest.raises(ValueError):compile_operators([e(10,20,[30])])
    rows=[e(10,20,[20,10]),e(40,30,[30,40])]
    lib=compile_operators(rows)
    with pytest.raises(ValueError,match="approval"):InducedOrderRouter(lib,rows)
    lib["programs"][0]["hypotheses"]=[["position",[0,1]]]
    with pytest.raises(ValueError,match="provenance"):InducedOrderRouter(lib,rows,host_approved=True)
