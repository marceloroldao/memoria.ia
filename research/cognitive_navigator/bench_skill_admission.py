"""Archived real traces, native validation, rejection and independent continuation."""
import copy
import json
import os
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_induced_goals import sources
from .live_online_goal_acquisition import fixture,run_router,KINDS
from .skill_admission import SkillAdmission

ARCHIVE=Path(__file__).parent/"results/M3_ONLINE_ACQUISITION_48773369817.json"

def reject(fn,reason):
    try:fn()
    except ValueError as e:
        assert reason in str(e),(reason,str(e));return str(e)
    raise AssertionError("expected rejection: "+reason)

def experiment(root):
    key=os.urandom(32);db=SkillAdmission(root/"skills",key)
    initial=db.initialize(sources(),host_approved=True)
    entries={a["kind"]:a["source"] for a in json.loads(ARCHIVE.read_bytes())["acquisition"]}
    cutoff=179
    events=[]
    with ExitStack() as stack:
        val=stack.enter_context(fixture(root/"validation",811,"frequencia",1000))
        hold=stack.enter_context(fixture(root/"hold",923,"vazao",10000))
        def checks(*kinds):return [(val[pol][k],val["tools"]) for k in kinds for pol in ("positive","negative")]
        def issue(k,cs):return db.issue(entries[k],cutoff,cs,host_approved=True)
        def admit(k,receipt,details):return db.admit(entries[k],cutoff,receipt,details,host_approved=True)
        # Intentional wrong expected value tests actual failed validation;
        # it is not counted as a failure of the original valid trace.
        bad=checks("current");c=copy.deepcopy(bad[0][0]);c["goals"][0]["value"]="invalidoracle"
        bad[0]=(c,bad[0][1])
        receipt,detail=issue("current",bad)
        assert receipt is None and not detail[0]["passed"]
        assert db.active()[1:]==(initial["sha"],initial["native_sequence"])
        events.append({"event":"failed_validation","generation":0,"details":detail})
        # Issue two sibling proposals from identical parent.
        comparison,cd=issue("comparison",checks("comparison"));history,hd=issue("history",checks("history"))
        assert comparison and history
        forged=copy.deepcopy(history);forged["body"]["candidate"]="0"*64
        errors={"forged":reject(lambda:admit("history",forged,hd),"untrusted"),
                "changed_validation":reject(lambda:admit("history",history,hd[:-1]),"mismatch"),
                "wrong_candidate":reject(lambda:admit("comparison",history,hd),"mismatch"),
                "wrong_key":reject(lambda:SkillAdmission(root/"skills",os.urandom(32)).active(),"untrusted")}
        other=SkillAdmission(root/"other",key);other.initialize(sources(),host_approved=True)
        errors["foreign_store"]=reject(lambda:other.admit(entries["history"],cutoff,history,hd,host_approved=True),"foreign")
        assert db.active()[1:]==(initial["sha"],initial["native_sequence"])
        t=monotonic();one=admit("history",history,hd);ms=(monotonic()-t)*1000
        assert one["generation"]==1 and one["programs"]==12 and one["native_sequence"]==initial["native_sequence"]+1
        events.append({"event":"history_admitted_after_failure","publication":one,"ms":ms})
        errors["stale_sibling"]=reject(lambda:admit("comparison",comparison,cd),"stale")
        errors["replay"]=reject(lambda:admit("history",history,hd),"stale")
        errors["missing_prior_validation"]=reject(lambda:issue("comparison",checks("comparison")),"prior validation missing")
        assert db.active()[1:]==(one["sha"],one["native_sequence"])
        comparison,cd=issue("comparison",checks("history","comparison"));assert comparison
        t=monotonic();two=admit("comparison",comparison,cd);ms=(monotonic()-t)*1000
        assert two["generation"]==2 and two["programs"]==13 and two["native_sequence"]==one["native_sequence"]+1
        events.append({"event":"comparison_revalidated","publication":two,"ms":ms})
        current,vd=issue("current",checks("history","comparison","current"));assert current
        t=monotonic();three=admit("current",current,vd);ms=(monotonic()-t)*1000
        assert three["generation"]==3 and three["programs"]==14 and three["native_sequence"]==two["native_sequence"]+1
        events.append({"event":"current_revalidated","publication":three,"ms":ms})
        cold=SkillAdmission(root/"skills",key)
        state,sha,seq=cold.active();assert sha==three["sha"] and seq==three["native_sequence"]
        router=cold.router();results=[]
        for k in KINDS:
            for pol in ("positive","negative"):
                c=hold[pol][k];out=run_router(router,c,hold)
                assert out["passed"],c["name"]
                results.append({"case":c,"result":out})
        assert cold.active()[1:]==(sha,seq)
    return {"protocol":"mcn-skill-admission-v1","provider_calls":0,"initial":initial,"events":events,
            "rejections":errors,"holdout":results,"final":three,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:report=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-skill-admission.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_SKILL_ADMISSION_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
