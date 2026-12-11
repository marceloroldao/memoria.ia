import json
import pytest
from research.cognitive_navigator.bench_goal_procedures import ARCHIVE
from research.cognitive_navigator.bench_adaptive_goal_procedures import SOURCE
from research.cognitive_navigator.goal_procedures import compile_library
from research.cognitive_navigator.adaptive_goal_procedures import revise,sha
from research.cognitive_navigator.separated_lexical_goals import SeparatedRouter,SeparatedGoalTools

def test_unknown_identity_history_still_blocks():
    a=ARCHIVE.read_bytes();base=compile_library(json.loads(a),source_sha=sha(a),host_approved=True)
    b=SOURCE.read_bytes();report=json.loads(b);h=sha(b)
    router=SeparatedRouter(base,revise(base,report,source_sha=h,host_approved=True),report,h)
    class T:
        cutoff=99
        def __init__(self):self.trace=[]
        def call(self,n,a):
            self.trace.append(n)
            if n=="timeline":return {"sequences":[10,71,99]}
            if n=="property_names_at":return {"status":"unresolved","reason":"revision_unavailable","property_names":[]}
            raise AssertionError("unexpected investigation")
    t=T();out=router.run("Consulte o vazão de alpha na penúltima revisão do registro de propriedades.",t)
    assert out["reason"]=="canonical_vocabulary_unconfirmed" and not out["packets"]
    assert t.trace==["timeline","property_names_at"]
