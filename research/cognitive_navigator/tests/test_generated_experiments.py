import pytest
from research.cognitive_navigator.generated_experiments import apply,compile_space,generate,learn,resolve,information
def row(a,b):return {"label":"opaque","inputs":a,"output":b,"origin":"test"}
def test_arity_distinguishes_first_two_from_drop_last():
    rows=[row([1,2,3],[1,2]),row([3,1,2],[3,1])]
    lib=compile_space(rows);assert lib["programs"][0]["status"]=="ambiguous"
    assert information(lib["programs"][0]["hypotheses"],[1,2,3])==0
    assert information(lib["programs"][0]["hypotheses"],[1,2,3,4])==1
    r=learn(rows,[1,2,3,4],lambda l,a:row(a,a[:2]),budget=1)
    assert len(r["events"][0]["inputs"])==4 and r["library"]["programs"][0]["status"]=="unique"
def test_generated_coordinates_unique_and_bounded():
    a=generate([1,2,3,4],(3,4));assert len(a)==48 and len(set(a))==48
    with pytest.raises(ValueError):generate([1,2,2,4],(3,))
def test_conflict_and_unknown_abstain():
    rows=[row([1,2,3],[1,3,2])]
    lib=compile_space(rows);assert lib["programs"][0]["status"]=="conflict"
    assert resolve(lib,rows,"opaque",[4,5,6]) is None
    assert resolve(lib,rows,"unknown",[4,5,6]) is None
def test_invalid_teacher_and_provenance():
    rows=[row([1,2,3],[1,2])]
    r=learn(rows,[1,2,3,4],lambda l,a:row([8,9,10],[8,9]),budget=1)
    assert r["observations"]==rows and not r["events"][0]["accepted"]
    lib=compile_space(rows);lib["source_sha"]="0"*64
    with pytest.raises(ValueError):resolve(lib,rows,"opaque",[1,2,3])
