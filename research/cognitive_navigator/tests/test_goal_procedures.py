import copy
import hashlib
import json
import pytest
from research.cognitive_navigator.goal_procedures import compile_library,GoalProcedureRouter,select_name
from research.cognitive_navigator.bench_goal_procedures import ARCHIVE
def source():
    raw=ARCHIVE.read_bytes()
    return json.loads(raw),hashlib.sha256(raw).hexdigest()
def test_compilation_rejects_failed_and_unapproved():
    d,h=source()
    with pytest.raises(ValueError):compile_library(d,source_sha=h)
    lib=compile_library(d,source_sha=h,host_approved=True)
    assert len(lib["programs"])==8
    serialized=json.dumps(lib)
    for c in d["cases"]:
        for g in c["case"]["goals"]:
            assert g["args"]["entity"] not in serialized
            if g.get("value"):assert g["value"] not in serialized
    d["cases"][0]["arms"]["vocabulary"]["passed"]=False
    with pytest.raises(ValueError):compile_library(d,source_sha=h,host_approved=True)
def test_discovery_ambiguity_and_absence():
    with pytest.raises(ValueError,match="ambiguous_vocabulary"):
        select_name("número",{"status":"labels_only","property_names":["numero","número"]})
    assert select_name("peso",{"status":"labels_only","property_names":["modelo"]})=="peso"
    assert select_name("número",{"status":"labels_only","property_names":["numero"]})=="numero"
def test_reject_unapproved_question_before_navigation():
    d,h=source();router=GoalProcedureRouter(compile_library(d,source_sha=h,host_approved=True))
    class Tools:trace=[];cutoff=100
    out=router.run("Não responda.",Tools())
    assert out["reason"]=="unknown_goal" and out["trace"]==[]
