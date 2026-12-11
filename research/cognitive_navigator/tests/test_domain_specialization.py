import pytest
from research.cognitive_navigator.domain_specialization import compatible,equivalence,rank,output,verified,compile_branch
from research.cognitive_navigator.induced_goal_procedures import encode,digest
def test_reinduction_does_not_require_parent_hypotheses():
    a=[5,1,4,2,3];b=[2,5,3,1,4]
    h=compatible([{"inputs":x,"output":sorted(x,reverse=True)} for x in (a,b)])
    assert equivalence(h)==1 and output(h,[1,5,4,3,2])==[5,4,3,2,1]
def test_rank_invariance():
    assert rank([30,10,20,50,40])==rank([300,100,200,500,400])
def test_unverified_source_rejected():
    with pytest.raises(ValueError,match="source mismatch"):
        verified({"label":"x","inputs":[1,2,3,4,5],"output":[1],"origin":"bad"},{})
def test_branch_tamper():
    with pytest.raises(ValueError):compile_branch("p",[{"label":"x","arity":3,"rows":[],"validation":None}],{})
