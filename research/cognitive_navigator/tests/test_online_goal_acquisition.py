import pytest
from research.cognitive_navigator.online_goal_acquisition import propose_one,persist
from research.cognitive_navigator.bench_induced_goals import sources
from research.cognitive_navigator.induced_goal_procedures import propose,encode

def test_failed_source_does_not_change_parent():
    src=sources();before=encode(propose(src))
    entry={"case":{"goals":[]},"arms":{"llm":{"passed":False,"packets":[]}}}
    assert propose_one(src,entry,40,host_approved=True)==(None,"source_failed")
    assert encode(propose(src))==before
def test_approval_and_validation_required():
    with pytest.raises(ValueError):propose_one([],{},40)
    with pytest.raises(ValueError):persist(None,None,validated=False,host_approved=True)
    with pytest.raises(ValueError):persist(None,None,validated=True)
