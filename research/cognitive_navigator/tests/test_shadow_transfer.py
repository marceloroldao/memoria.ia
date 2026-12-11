import json
from research.cognitive_navigator.bench_shadow_transfer import ARCHIVE,SOURCE,NOVEL,question
from research.cognitive_navigator.skill_transfer import abstract,bind_question
from research.cognitive_navigator.shadow_transfer import ShadowTransfer

def test_unseen_roles_bind_without_target_list():
    schema=abstract(json.loads(ARCHIVE.read_text())["families"][-1]["program"],SOURCE)
    assert all(bind_question(schema,question(b))==b for b in NOVEL)

def test_unknown_grammar_does_not_access_memory():
    schema=abstract(json.loads(ARCHIVE.read_text())["families"][-1]["program"],SOURCE)
    r=ShadowTransfer(schema)
    assert r.propose("Qual o endereço da impressora?",None)["operations"]==0
    assert r.propose(question(NOVEL[0]).replace("está","não está"),None)["status"]=="unresolved"
