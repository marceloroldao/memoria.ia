"""Repeat exact prior goals and oracle, compare archived case definitions."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_goal_procedures import ARCHIVE
from .bench_adaptive_goal_procedures import SOURCE,experiment
from .goal_procedures import compile_library
from .adaptive_goal_procedures import revise,sha,AdaptiveRouter
from .separated_lexical_goals import SeparatedRouter,SeparatedGoalTools
PRIOR=Path(__file__).parent/"results/M3_ADAPTIVE_GOAL_48768649897.json"

def main():
    assert native_bdr_available()
    a=ARCHIVE.read_bytes();base=compile_library(json.loads(a),source_sha=sha(a),host_approved=True)
    b=SOURCE.read_bytes();report=json.loads(b);h=sha(b);rev=revise(base,report,source_sha=h,host_approved=True)
    prior=json.loads(PRIOR.read_bytes())
    out={"protocol":"mcn-lexical-regression-v1","provider_calls":0,"prior_archive_sha":sha(PRIOR.read_bytes()),"cases":[]}
    arms={"prior":AdaptiveRouter(base,rev,report,h).run,"separated":SeparatedRouter(base,rev,report,h).run}
    with TemporaryDirectory() as tmp:
        for idx,(seed,p,spoken,n) in enumerate(((311,"frequencia","frequência",1000),(527,"potencia","potência",10000))):
            g=experiment(Path(tmp)/str(seed),arms,seed,p,spoken,n,tool_classes={"separated":SeparatedGoalTools})
            archived=prior["cases"][idx]
            assert [c["case"] for c in g["cases"]]==[c["case"] for c in archived["cases"]]
            for c,old in zip(g["cases"],archived["cases"]):
                assert c["arms"]["prior"]["outcome"]==old["arms"]["adapted"]["outcome"]
                a=c["arms"]["separated"]
                assert a["outcome"] not in ("wrong_packet","unsafe_nonempty")
                if c["case"]["group"]=="unseen":assert not a["passed"] and not a["packets"]
                else:assert a["passed"],c["case"]["name"]
                if c["case"]["name"]=="new_previous":
                    assert a["packets"][0]["data"]["reason"]=="identity_uncertain"
                    assert a["packets"][0]["data"]["value"] is None
                    assert a["packets"][0]["lexical_binding"]["alias_coverage_complete"] is False
            out["cases"].append(g)
    p=Path("benchmark-results/mcn-lexical-regression.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
    print("MCN_LEXICAL_REGRESSION_RESULT "+json.dumps(out,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
