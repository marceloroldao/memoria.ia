import copy
import pytest
from research.cognitive_navigator.induced_goal_procedures import derive,propose,InducedRouter
from research.cognitive_navigator.bench_induced_goals import sources

def observed(e="alpha",p="codigo",s=10):
    a={"entity":e,"property":p,"sequence":s}
    return [{"name":"property_at","args":a,"handle":"p1"}],[{"tool":"property_at","args":a}]

def test_induce_without_named_grammar():
    trace,final=observed()
    p=derive("Na posição 10, busque codigo para alpha.",trace,final,40)
    assert p["pattern"]=="na posição {s1}, busque {property} para {entity}."
    assert p["steps"]==[{"op":"property_at","args":{"entity":"$entity","property":"$property","sequence":"$s1"}}]

@pytest.mark.parametrize("q",["codigo de alpha e alpha na sequência 10?","codigo de alpha na sequência 10 ou 10?","codigo e código de alpha na sequência 10?","codigo de alpha na sequência 10 ou 11?"])
def test_ambiguous_bindings_rejected(q):
    trace,final=observed()
    with pytest.raises(ValueError):derive(q,trace,final,40)

def test_unobserved_temporal_dependency_and_lexical_mapping_rejected():
    trace,final=observed()
    with pytest.raises(ValueError):derive("codigo de alpha na revisão anterior?",trace,final,40)
    with pytest.raises(ValueError):derive("código de alpha na sequência 10?",trace,final,40)
    trace,final=observed(s=40)
    with pytest.raises(ValueError,match="ambiguous temporal"):derive("codigo de alpha na sequência 40?",trace,final,40)

def test_recompile_provenance_and_approval():
    src=sources();lib=propose(src)
    assert len(lib["programs"])==11 and lib["accepted_source_traces"]==18
    with pytest.raises(ValueError,match="approval"):InducedRouter(lib,src)
    InducedRouter(lib,src,host_approved=True)
    altered=copy.deepcopy(lib);altered["programs"][0]["pattern"]="invented {entity}?"
    with pytest.raises(ValueError,match="provenance"):InducedRouter(altered,src,host_approved=True)
