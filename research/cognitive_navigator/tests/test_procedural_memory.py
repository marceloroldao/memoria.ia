import copy
import pytest
from research.cognitive_navigator.bench_procedural_memory import trained,ARCHIVE
from research.cognitive_navigator.procedural_memory import compile_validated,encode,validate
import json

def test_compiled_program_removes_example_entities_and_values():
    program=trained();s=encode(program).decode()
    data=json.loads(ARCHIVE.read_text());case=data["cases"][0]
    assert case["expected"].casefold() not in s
    for bridge in case["modes"]["autonomous"]["result"]["metrics"]["evidence_path"]["bridges"]:
        assert bridge[0] not in s
    assert program["output"]=="$2"

def test_requires_explicit_oracle_and_structural_validation():
    data=json.loads(ARCHIVE.read_text());c=data["cases"][0];result=c["modes"]["autonomous"]["result"]
    with pytest.raises(ValueError,match="external"):
        compile_validated(c["question"],c["proposal"]["stages"],result,oracle_passed=False)
    bad=copy.deepcopy(result);bad["metrics"]["evidence_path"]["passed"]=False
    with pytest.raises(ValueError,match="structural"):
        compile_validated(c["question"],c["proposal"]["stages"],bad,oracle_passed=True)

def test_invalid_topology_rejected():
    p=trained();p["templates"][1].remove("$0")
    with pytest.raises(ValueError,match="topology"):validate(p)
