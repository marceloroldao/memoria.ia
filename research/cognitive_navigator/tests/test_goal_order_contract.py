import pytest
from research.cognitive_navigator.goal_order_contract import parse,arrange

def q(a,b,m):return f"Compare a investigação do peso de alpha na sequência {a} e na {b}, {m}."
@pytest.mark.parametrize("a,b,m,expected",[(20,10,"nessa ordem",[20,10]),(20,10,"em ordem inversa",[10,20]),(10,20,"em ordem inversa",[20,10]),(20,10,"em ordem cronológica",[10,20]),(10,20,"do mais recente ao mais antigo",[20,10]),(20,10,"entregue apenas o primeiro estado mencionado",[20]),(20,10,"entregue apenas o estado mais antigo",[10])])
def test_order(a,b,m,expected):assert parse(q(a,b,m),40)["delivery"]==expected
def test_unsupported_and_future():
    assert parse(q(10,20,"em ordem inversa e cronológica"),40) is None
    assert parse("Não "+q(10,20,"em ordem inversa"),40) is None
    with pytest.raises(ValueError):parse(q(41,20,"entregue apenas o segundo estado mencionado"),40)
    with pytest.raises(ValueError):parse(q(20,20,"nessa ordem"),40)
def p(s,e="alpha"):
    return {"tool":"property_at","args":{"entity":e,"property":"peso","sequence":s},"admitted":False,"truth_verified":False}
def test_only_exact_set_can_reorder():
    a,b=p(10),p(20);expected=[{k:v[k] for k in ("tool","args")} for v in (a,b)]
    assert arrange([b,a],expected)==[a,b]
    for packets in ([a],[a,b,p(30)],[a,a],[a,p(20,"beta")],[a,{**b,"truth_verified":True}]):
        with pytest.raises(ValueError):arrange(packets,expected)
