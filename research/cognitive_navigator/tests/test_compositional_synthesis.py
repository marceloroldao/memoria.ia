import pytest
from research.cognitive_navigator.compositional_synthesis import grammar,execute,compile_library,acquire,SynthesisShadow
def row(a,b,l="opaque"):return {"label":l,"inputs":a,"output":b,"origin":"test"}
def test_synthesis_composes_primitives_not_fixed_operator():
    rows=[row([1,2,3],[3,2]),row([3,1,4,2],[2,4])]
    lib=compile_library(rows)
    assert ["reverse","first2"] in lib["programs"][0]["hypotheses"]
    assert not compile_library(rows,mode="fixed")["programs"][0]["hypotheses"]
    r=SynthesisShadow(lib,rows,host_approved=True)
    # May remain ambiguous depending on competing expressions: no guess.
    y,_=r.predict("opaque",[9,2,8,1,5],[9,2,8,1,5])
    assert y is None or y==[5,1]
def test_held_arity_ambiguity_is_not_hidden_by_shortest_program():
    rows=[row([1,2,3],[2]),row([4,1,2,3],[1,2]),row([2,4,1,3],[4,1])]
    lib=compile_library(rows);r=SynthesisShadow(lib,rows,host_approved=True)
    assert r.predict("opaque",[1,2,3,4,5],[1,2,3,4,5])==(None,"ambiguous_prediction")
def test_bounds_and_tamper():
    assert len(grammar())<=585
    with pytest.raises(ValueError):grammar(4)
    rows=[row([1,2,3],[1,2,3])]
    lib=compile_library(rows)
    with pytest.raises(ValueError):SynthesisShadow(lib,rows)
    r=SynthesisShadow(lib,rows,host_approved=True)
    assert r.predict("opaque",[1,2,3,9],[1,2,3,4])[0] is None
    lib["source_sha"]="0"*64
    with pytest.raises(ValueError):SynthesisShadow(lib,rows,host_approved=True)
def test_teacher_wrong_coordinate_does_not_update():
    rows=[row([1,2,3],[2,3,1])]
    r=acquire(rows,[1,2,3,4],lambda l,a:row([8,9,10],[8]),budget=1)
    assert r["observations"]==rows and not r["events"][0]["accepted"]
