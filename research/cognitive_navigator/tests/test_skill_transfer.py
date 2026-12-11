import json
import pytest
from research.cognitive_navigator.bench_skill_transfer import ARCHIVE,SOURCE,TARGETS,question
from research.cognitive_navigator.skill_transfer import abstract,instantiate,bind_question,TransferRouter

def source():return json.loads(ARCHIVE.read_text())["families"][-1]["program"]

def test_roundtrip_and_role_binding():
    f=source();s=abstract(f,SOURCE)
    assert instantiate(s,SOURCE)==f
    for b in TARGETS:assert bind_question(s,question(b))==b
    assert bind_question(s,question(TARGETS[0]).replace("está","não está")) is None

def test_no_unapproved_transfer():
    s=abstract(source(),SOURCE);r=TransferRouter(s,TARGETS[:1])
    assert r.run(question(TARGETS[1]),None)["operations"]==0
    assert r.run(question(TARGETS[1]),None)["reason"]=="unapproved_transfer"

def test_collision_rejected():
    s=abstract(source(),SOURCE)
    with pytest.raises(ValueError,match="duplicate"):instantiate(s,{**TARGETS[0],"property":TARGETS[0]["subject"]})
    with pytest.raises(ValueError,match="grammar"):instantiate(s,{**TARGETS[0],"property":"minha"})
