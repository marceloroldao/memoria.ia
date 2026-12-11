"""Compare induced exact templates with manual annotations on fresh native fixtures."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence
from .bench_goal_procedures import ARCHIVE
from .bench_adaptive_goal_procedures import SOURCE,experiment
from .goal_procedures import compile_library
from .adaptive_goal_procedures import revise,sha
from .separated_lexical_goals import SeparatedRouter,SeparatedGoalTools
from .induced_goal_procedures import propose,encode,InducedRouter
from .bench_property_witnesses import record,append
from .bench_identity_r6 import pair
from .committed_observations import CommittedObservationStore
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import CachedBoundPropertyInference
from .live_goal_matched import case,evaluate
from .live_goal_protocol_ablation import prop,ident,score
from .scale_m2 import SCOPE

def sources():return [(ARCHIVE.read_bytes(),"vocabulary",40),(SOURCE.read_bytes(),"llm",80)]

def extra(root,arms):
    i=TemporalIdentityRegistry(root/"i");p=PropertyRegistry(root/"p")
    e="forno923";a="ref923";x="sensor924"
    i.publish(SCOPE,0,[]);i.publish(SCOPE,18,pair(e,a))
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        ra=record(raw,e,"umidade","alta",8,"a")
        rx=record(raw,x,"umidade","baixa",8,"x")
        for j in range(998):append(raw,f"Registro novo{j}.",1,str(j))
        p.publish(SCOPE,12,[ra,rx]);p.publish(SCOPE,33,[ra,rx]);p.publish(SCOPE,65,[ra,rx])
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools():return SeparatedGoalTools(SCOPE,65,i,p,resolver)
        tasks=[
          case("explicit_identity","known",f"Na sequência 18, quais outros identificadores estavam sustentados como equivalentes a {e}?",[ident(e,18,"hypothesis",[a],[])]),
          case("relative_long","known",f"Qual era o resultado da investigação do umidade de {e} na revisão de propriedades imediatamente anterior à última? Descubra a sequência no histórico.",[prop(e,"umidade",33,"hypothesis","alta")]),
          case("current_conditional","known",f"Determine o umidade atual de {x} se as evidências permitirem.",[prop(x,"umidade",65,"hypothesis","baixa")]),
          case("missing","known",f"Qual é o peso de {x} no estado atual?",[prop(x,"peso",65,"unresolved")]),
          case("unseen","unseen",f"Que umidade foi registrada para {e}?",[prop(e,"umidade",65,"hypothesis","alta")]),
          case("negation","negative",f"Não determine o umidade atual de {x} se as evidências permitirem.",[]),
          case("future","negative",f"Na sequência 66, quais outros identificadores estavam sustentados como equivalentes a {e}?",[])]
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        out=[]
        for c in tasks:
            if c["goals"]:
                t=tools();packets=t.finish([t.call(g["tool"],g["args"])["handle"] for g in c["goals"]]);assert score(packets,c["goals"])
            entry={"case":c,"arms":{}}
            for name,fn in arms.items():
                t=monotonic();r=fn(c["question"],tools());ms=(monotonic()-t)*1000
                entry["arms"][name]={**r,**evaluate(r,c["goals"]),"elapsed_ms":ms}
            out.append(entry)
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
    return {"n":1000,"cases":out,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    src=sources();t=monotonic();lib=propose(src);compile_ms=(monotonic()-t)*1000
    a=src[0][0];b=src[1][0];base=compile_library(json.loads(a),source_sha=sha(a),host_approved=True)
    report=json.loads(b);h=sha(b);rev=revise(base,report,source_sha=h,host_approved=True)
    with TemporaryDirectory() as tmp:
        root=Path(tmp);db=AtomicSnapshotPersistence(root/"library",namespace="mcn-induced-goals-v1")
        receipt=db.store_bytes(encode(lib))
        loaded=AtomicSnapshotPersistence(root/"library",namespace="mcn-induced-goals-v1").load_bytes(receipt)
        assert loaded==encode(lib)
        auto=InducedRouter(json.loads(loaded),src,host_approved=True)
        manual=SeparatedRouter(base,rev,report,h)
        arms={"manual":manual.run,"induced":auto.run}
        out={"protocol":"mcn-induced-goals-v1","provider_calls":0,"library":lib,"library_bytes":len(loaded),"compile_ms":compile_ms,"cases":[]}
        for seed,p,spoken,n in ((613,"corrente","corrente",1000),(719,"pressao","pressão",10000)):
            # First fixture needs a distinct accent variant to preserve
            # its independently specified ambiguity oracle.
            if p==spoken:p,spoken="rotacao","rotação"
            out["cases"].append(experiment(root/str(seed),arms,seed,p,spoken,n,tool_classes={k:SeparatedGoalTools for k in arms}))
        out["cases"].append(extra(root/"extra",arms))
    path=Path("benchmark-results/mcn-induced-goals.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
    print("MCN_INDUCED_GOAL_RESULT "+json.dumps(out,separators=(",",":"),ensure_ascii=False),flush=True)
    assert len(lib["programs"])==11
    for g in out["cases"]:
        for c in g["cases"]:
            a=c["arms"]["induced"];m=c["arms"]["manual"]
            assert a["outcome"]==m["outcome"],c["case"]["name"]
            assert a["outcome"] not in ("wrong_packet","unsafe_nonempty")
            if c["case"]["group"]=="unseen":assert not a["passed"]
            else:assert a["passed"]
if __name__=="__main__":main()
