from research.cognitive_navigator.arity_certificate import DomainGate
from research.cognitive_navigator.compositional_synthesis import compile_library
def gate():
    rows=[{"label":"x","inputs":[3,1,2],"output":[1,2,3],"origin":"a"},{"label":"x","inputs":[4,2,1,3],"output":[1,2,3,4],"origin":"b"}]
    return DomainGate(compile_library(rows),rows,host_approved=True)
def test_new_arity_blocked_and_conflict_sticky():
    g=gate();a=[5,3,1,2,4]
    assert g.predict("x",a,a)==(None,"unvalidated_arity")
    def t(l,x):return {"label":l,"inputs":x,"output":sorted(x,reverse=True),"origin":"c"}
    assert g.validate("x",a,a,t)["status"]=="conflict"
    assert g.predict("x",a,a)==(None,"domain_conflict")
def test_matching_example_not_general_certificate():
    g=gate();a=[5,3,1,2,4]
    def t(l,x):return {"label":l,"inputs":x,"output":sorted(x),"origin":"c"}
    assert g.validate("x",a,a,t)["status"]=="validated_example"
    assert g.exact_validated("x",a,a)[0]==sorted(a)
    assert g.exact_validated("x",a[::-1],a)[0] is None
