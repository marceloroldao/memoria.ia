import json
import copy
import pytest
from research.cognitive_navigator.bench_adaptive_goal_procedures import ARCHIVE,SOURCE
from research.cognitive_navigator.goal_procedures import compile_library,encode
from research.cognitive_navigator.adaptive_goal_procedures import revise,sha,AdaptiveRouter

def fixture():
    src=ARCHIVE.read_bytes();base=compile_library(json.loads(src),source_sha=sha(src),host_approved=True)
    raw=SOURCE.read_bytes();return base,json.loads(raw),sha(raw)
def test_revision_provenance_and_immutable_parent():
    base,report,digest=fixture();old=encode(base)
    with pytest.raises(ValueError):revise(base,report,source_sha=digest)
    rev=revise(base,report,source_sha=digest,host_approved=True)
    assert len(rev["patches"])==4 and encode(base)==old
    AdaptiveRouter(base,rev,report,digest)
    bad=copy.deepcopy(rev);bad["patches"][0]["final"]=[0]
    if bad==rev:bad["patches"][0]["name"]="fake"
    with pytest.raises(ValueError):AdaptiveRouter(base,bad,report,digest)
    report["cases"][7]["arms"]["llm"]["passed"]=False
    with pytest.raises(ValueError):revise(base,report,source_sha=digest,host_approved=True)
def test_revision_rejects_unseen_and_negated():
    base,report,digest=fixture()
    router=AdaptiveRouter(base,revise(base,report,source_sha=digest,host_approved=True),report,digest)
    class Tools:trace=[];cutoff=80
    for q in ("Não consulte o código de alpha na penúltima revisão do registro de propriedades.","Qual o código?"):
        assert router.run(q,Tools())["reason"]=="unknown_goal"

def test_uncertain_vocabulary_never_selects_unconfirmed_coordinate():
    base,report,digest=fixture()
    router=AdaptiveRouter(base,revise(base,report,source_sha=digest,host_approved=True),report,digest)
    class Tools:
        cutoff=80
        def __init__(self):self.trace=[]
        def call(self,n,a):
            self.trace.append(n)
            if n=="timeline":return {"sequences":[10,30,80]}
            if n=="property_names_at":return {"status":"unresolved","reason":"identity_uncertain","property_names":[]}
            raise AssertionError("unconfirmed property queried")
    t=Tools();out=router.run("Consulte o número de alpha na penúltima revisão do registro de propriedades.",t)
    assert out["reason"]=="canonical_vocabulary_unconfirmed" and not out["packets"]
    assert t.trace==["timeline","property_names_at"]
