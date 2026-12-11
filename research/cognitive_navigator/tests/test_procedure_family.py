import copy
import pytest
from research.cognitive_navigator.bench_procedural_memory import trained
from research.cognitive_navigator.procedure_family import merge,encode_family,validate_family

def test_duplicate_and_order_invariant():
    p=trained();q=copy.deepcopy(p)
    q["templates"][0]=["a","identificação","da","minha","antena","é","$0"]
    assert encode_family(merge([p,q]))==encode_family(merge([q,p,p]))
    assert [len(a) for a in merge([p,q])["alternatives"]]==[2,1,1]

def test_incompatible_question_and_wrong_slot():
    p=trained();q=copy.deepcopy(p);q["question_tokens"].append("extra")
    with pytest.raises(ValueError,match="incompatible"):merge([p,q])
    f=merge([p]);f["alternatives"][1][0][-1]="$2"
    with pytest.raises(ValueError,match="topology"):validate_family(f)
