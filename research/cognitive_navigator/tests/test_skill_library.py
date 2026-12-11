import copy
import pytest
from research.cognitive_navigator.bench_procedural_memory import trained
from research.cognitive_navigator.procedure_family import merge
from research.cognitive_navigator.skill_library import build_library,encode_library,SkillRouter,validate_library

def test_duplicate_and_order_invariance():
    a=merge([trained()]);entries=[(a,["Pergunta alternativa?"],"source 1"),(a,["Outra pergunta?"],"source 2")]
    lib=build_library(entries)
    assert len(lib["skills"])==1
    assert encode_library(lib)==encode_library(build_library(entries[::-1]+entries))

def test_unknown_and_ambiguous_do_not_touch_memory():
    a=merge([trained()]);b=copy.deepcopy(a)
    b["question_tokens"]=b["question_tokens"]+["extra"]
    router=SkillRouter(build_library([(a,["Ambígua?"],"source 1"),(b,["Ambígua?"],"source 2")]))
    assert router.run("Não reconhecida?",None)["reason"]=="unknown_skill"
    assert router.run("Ambígua?",None)["reason"]=="ambiguous_skill"

def test_checksum_rejected_and_snapshot_frozen():
    a=merge([trained()]);lib=build_library([(a,[],"source")])
    router=SkillRouter(lib)
    lib["skills"][0]["skill_id"]="0"*64
    with pytest.raises(ValueError,match="checksum"):validate_library(lib)
    assert router.run("Não reconhecida?",None)["route"]["candidate_count"]==0
