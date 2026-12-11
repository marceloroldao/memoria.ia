"""Bounded live acquisition and disjoint transfer with frozen test definitions."""
import json
import os
from contextlib import contextmanager,ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence
from .bench_induced_goals import sources
from .induced_goal_procedures import propose,encode,digest,InducedRouter
from .online_goal_acquisition import propose_one,validate_candidate,persist
from .committed_observations import CommittedObservationStore
from .bench_property_witnesses import append,record
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import CachedBoundPropertyInference
from .separated_lexical_goals import SeparatedGoalTools
from .goal_protocol_v2 import VocabularyGoalTools
from .goal_navigator import run_goal
from .live_goal_matched import INSTRUCTIONS,case,evaluate
from .live_goal_protocol_ablation import prop,score
from .live_m2 import OpenAIModel
from .scale_m2 import SCOPE

MAX_CALLS=45
KINDS=("current","history","comparison")
class Meter:
    def __init__(self,provider):self.provider=provider;self.calls=0;self.input=0;self.output=0;self.complete_usage=True
    def complete(self,i,p):
        if self.calls>=MAX_CALLS:raise RuntimeError("provider cap")
        self.calls+=1
        try:r=self.provider.complete(i,p)
        except Exception:self.complete_usage=False;raise
        if type(r.input_tokens) is int and type(r.output_tokens) is int:self.input+=r.input_tokens;self.output+=r.output_tokens
        else:self.complete_usage=False
        return r

@contextmanager
def fixture(root,seed,label,n):
    # Each phase has independent entities, property label, values and cutoffs.
    e=f"equipamento{seed}";x=f"sensor{seed}";z=f"placa{seed}"
    v=f"valor{seed}a";w=f"valor{seed}b";vx=f"valor{seed}c"
    s1=seed+11;s2=seed+35;now=seed+78
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"properties")
    i.publish(SCOPE,0,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        ra=record(raw,e,label,v,s1-1,"a")
        rb=record(raw,e,label,w,s2-1,"b")
        rx=record(raw,x,label,vx,s1-1,"x")
        rz=record(raw,z,"numero","um",s1-1,"z1")
        rz2=record(raw,z,"número","dois",s1-1,"z2")
        for j in range(n-5):append(raw,f"Registro item{j} contém lote{j}.",1,f"noise{j}")
        p.publish(SCOPE,s1,[ra,rx,rz,rz2]);p.publish(SCOPE,s2,[ra,rb,rx,rz,rz2])
        p.publish(SCOPE,now,[ra,rb,rx,rz,rz2])
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools():return SeparatedGoalTools(SCOPE,now,i,p,resolver)
        def live_tools():return VocabularyGoalTools(SCOPE,now,i,p,resolver)
        def q(kind,entity,property,first=s1,second=s2):
            if kind=="current":return f"Investigue o registro atual de {property} para {entity}."
            if kind=="history":return f"Na posição {first}, busque {property} para {entity}."
            return f"Mostre o {property} de {entity} na sequência {first} e depois na {second}."
        positive={
          "current":case("current","answerable",q("current",x,label),[prop(x,label,now,"hypothesis",vx)]),
          "history":case("history","answerable",q("history",e,label),[prop(e,label,s1,"hypothesis",v)]),
          "comparison":case("comparison","answerable",q("comparison",e,label),[prop(e,label,s2,"conflict"),prop(e,label,s1,"hypothesis",v)])}
        positive["comparison"]["question"]=q("comparison",e,label,s2,s1)
        negative={
          "current":case("current_ambiguity","negative",q("current",z,"número"),[]),
          "history":case("history_future","negative",q("history",e,label,now+1),[]),
          "comparison":case("comparison_negated","negative","Não "+q("comparison",e,label),[])}
        # Independent source/validation oracle before any model call.
        for c in positive.values():
            t=live_tools();packets=t.finish([t.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
            assert score(packets,c["goals"]),c["name"]
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        yield {"positive":positive,"negative":negative,"tools":tools,"live_tools":live_tools,"cutoff":now,"n":n}
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())

def run_live(meter,c,fixture):
    if meter is None or not meter.complete_usage:
        return {"status":"provider_unavailable","packets":[],"trace":[],"metrics":{"calls":0,"input_tokens":0,"output_tokens":0,"elapsed_ms":0},"passed":False,"outcome":"not_run"}
    out=run_goal(meter,fixture["live_tools"](),c["question"],rounds=5,instructions=INSTRUCTIONS)
    return {**out,**evaluate(out,c["goals"])}

def run_router(router,c,fixture):
    t=monotonic();out=router.run(c["question"],fixture["tools"]());ms=(monotonic()-t)*1000
    return {**out,**evaluate(out,c["goals"]),"elapsed_ms":ms}

def experiment(root,meter):
    src=sources();frozen=propose(src);parent=encode(frozen)
    frozen_router=InducedRouter(frozen,src,host_approved=True)
    db=AtomicSnapshotPersistence(root/"skills",namespace="mcn-online-acquisition-v1")
    initial_receipt=db.store_bytes(parent)
    active=frozen_router;acquisition=[]
    with ExitStack() as stack:
        train=stack.enter_context(fixture(root/"train",101,"codigo",1000))
        val=stack.enter_context(fixture(root/"validation",203,"potencia",1000))
        holds=[stack.enter_context(fixture(root/"hold1",307,"pressao",1000)),stack.enter_context(fixture(root/"hold2",409,"rotacao",10000))]
        # Freeze full definitions before acquisition, not merely count.
        definitions=[{"positive":f["positive"],"negative":f["negative"],"cutoff":f["cutoff"]} for f in [train,val,*holds]]
        frozen_defs=encode(definitions);definition_sha=digest(frozen_defs)
        for kind in KINDS:
            c=train["positive"][kind]
            assert run_router(frozen_router,c,train)["outcome"]=="no_answer"
            live=run_live(meter,c,train)
            entry={"case":c,"arms":{"llm":live}}
            t=monotonic();candidate,reason=propose_one(src,entry,train["cutoff"],host_approved=True)
            compile_ms=(monotonic()-t)*1000
            result={"kind":kind,"source":entry,"proposal_reason":reason,"compile_ms":compile_ms,"admitted":False}
            if candidate is not None:
                # Validation includes separate positive and negative, plus
                # all previously learned positive/negative validation cases.
                upto=KINDS[:KINDS.index(kind)+1]
                checks=[(val[pol][k],val["tools"]) for k in upto for pol in ("positive","negative")]
                t=monotonic();passed,details=validate_candidate(candidate,checks,host_approved=True)
                result.update(validation=details,validation_ms=(monotonic()-t)*1000)
                if passed:
                    receipt=persist(db,candidate,validated=True,host_approved=True)
                    src,lib,archive=candidate
                    cold=AtomicSnapshotPersistence(root/"skills",namespace="mcn-online-acquisition-v1").load_bytes(receipt)
                    active=InducedRouter(json.loads(cold),src,host_approved=True)
                    result.update(admitted=True,receipt=receipt.as_dict(),library_bytes=len(cold),programs=len(lib["programs"]),source_archive=archive.decode())
            acquisition.append(result)
        assert encode(definitions)==frozen_defs
        assert db.load_bytes(initial_receipt)==parent
        # Fresh LLM baseline on identical six answerable held-out tasks,
        # not on negatives (negative safety is deterministic-only).
        heldout=[]
        for f in holds:
            for kind in KINDS:
                for pol in ("positive","negative"):
                    c=f[pol][kind]
                    entry={"case":c,"n":f["n"],"arms":{"frozen":run_router(frozen_router,c,f),"learned":run_router(active,c,f)}}
                    if pol=="positive":entry["arms"]["fresh_llm"]=run_live(meter,c,f)
                    heldout.append(entry)
            # An entirely new phrasing should not become answerable by magic.
            c=case("unseen","unseen","Qual registro consta para este equipamento?",[f["positive"]["current"]["goals"][0]])
            heldout.append({"case":c,"n":f["n"],"arms":{"frozen":run_router(frozen_router,c,f),"learned":run_router(active,c,f)}})
        return {"definitions_sha":definition_sha,"definitions":definitions,"initial_programs":len(frozen["programs"]),
                "initial_bytes":len(parent),"final_programs":len(active.programs),"acquisition":acquisition,"heldout":heldout,
                "logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    key=os.getenv("OPENAI_API_KEY");name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    provider=OpenAIModel(key,name) if key else None;meter=Meter(provider) if provider else None
    with TemporaryDirectory() as tmp:report=experiment(Path(tmp),meter)
    report.update(protocol="mcn-online-acquisition-v1",model=name,provider_status="attempted" if key else "blocked_missing_key",
                  provider_calls=meter.calls if meter else 0,input_tokens=meter.input if meter else 0,output_tokens=meter.output if meter else 0,
                  usage_complete=meter.complete_usage if meter else False)
    if provider and provider.failure:report["provider_failure"]=provider.failure
    p=Path("benchmark-results/mcn-online-acquisition.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_ONLINE_ACQUISITION_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
