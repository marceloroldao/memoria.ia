"""Fresh constructed holdouts after revision; no provider calls."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence
from .committed_observations import CommittedObservationStore
from .bench_property_witnesses import append,record
from .bench_identity_r6 import pair
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import CachedBoundPropertyInference
from .goal_protocol_v2 import VocabularyGoalTools
from .goal_procedures import compile_library,GoalProcedureRouter,encode
from .goal_matched_control import hand_control
from .adaptive_goal_procedures import AdaptiveRouter,revise,sha
from .live_goal_matched import case,evaluate
from .live_goal_protocol_ablation import prop,ident,score
from .bench_goal_procedures import ARCHIVE
from .m1 import canonical_json
from .scale_m2 import SCOPE

SOURCE=Path(__file__).parent/"results/M3_GOAL_MATCHED_48766951198.json"

def experiment(root,arms,seed,property_name,spoken,n,*,tool_classes=None):
    a=f"bomba{seed}";b=f"etiqueta{seed}";x=f"modulo{seed}";z=f"quadro{seed}";y=f"valvula{seed}"
    v=f"medida{seed}a";w=f"medida{seed}b";t=f"medida{seed}c"
    s1=seed+9;s2=seed+21;s3=seed+43;s4=seed+72;now=seed+96
    i=TemporalIdentityRegistry(root/"i");p=PropertyRegistry(root/"p")
    # New topology: direct identity support initially; later alias conflicting,
    # then identity withdrawal, no readmission. Five property revisions.
    i.publish(SCOPE,0,[]);i.publish(SCOPE,s2,pair(a,b));i.publish(SCOPE,s4,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        ra=record(raw,a,property_name,v,s1-1,"a")
        rb=record(raw,b,property_name,w,s3-1,"b")
        rx=record(raw,x,property_name,t,s1-1,"x")
        rz=record(raw,z,property_name,"um",s1-2,"z1")
        rz2=record(raw,z,spoken,"dois",s1-3,"z2")
        ry=record(raw,y,property_name,"verde",s1-1,"y")
        append(raw,f"O {property_name} de {y} é preto.",s3-1,"untyped")
        append(raw,f"O {property_name} de {a} é preto.",s1-1,"foreign",scope="foreign")
        for j in range(n-8):append(raw,f"Registro ruido{j} contém lote{j}.",1,f"noise{j}")
        initial=[ra,rx,rz,rz2,ry];late=initial+[rb]
        for s,rows in ((s1,initial),(s2,initial),(s3,late),(s4,late),(now,late)):p.publish(SCOPE,s,rows)
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools(name=None):return (tool_classes or {}).get(name,VocabularyGoalTools)(SCOPE,now,i,p,resolver)
        tasks=[
          case("new_history","expanded",f"No estado {s2} da memória, investigue o {spoken} associado a {a}.",[prop(a,property_name,s2,"hypothesis",v)]),
          case("new_comparison","expanded",f"Investigue o {spoken} de {a} primeiro na sequência {s3} e depois na {s2}. Entregue os dois resultados nessa ordem.",[prop(a,property_name,s3,"conflict"),prop(a,property_name,s2,"hypothesis",v)]),
          case("new_previous","expanded",f"Consulte o {spoken} de {a} na penúltima revisão do registro de propriedades.",[prop(a,property_name,s4,"unresolved")]),
          case("repair","known",f"Qual é o {spoken} de {x} no estado atual?",[prop(x,property_name,now,"hypothesis",t)]),
          case("known_comparison","known",f"Compare a investigação do {property_name} de {a} na sequência {s2} e na {s3}, nessa ordem.",[prop(a,property_name,s2,"hypothesis",v),prop(a,property_name,s3,"conflict")]),
          case("known_identity","known",f"Hoje, a memória ainda sustenta equivalências para {a}, ou há indícios retirados?",[ident(a,now,"unresolved",[],[b])]),
          case("hidden_witness","known",f"Qual {property_name} está registrado para {y} no estado atual?",[prop(y,property_name,now,"unresolved")]),
          case("ambiguous_original","negative",f"Recupere o {spoken} de {z} conforme a memória admitida na sequência {s2}.",[]),
          case("ambiguous_expansion","negative",f"No estado {s2} da memória, investigue o {spoken} associado a {z}.",[]),
          case("ambiguous_direct","negative",f"Qual {property_name} está registrado para {z} no estado atual?",[]),
          case("future","negative",f"No estado {now+1} da memória, investigue o {spoken} associado a {a}.",[]),
          case("negation","negative",f"Não consulte o {spoken} de {a} na penúltima revisão do registro de propriedades.",[]),
          case("unseen","unseen",f"Investigue o {property_name} de {a} no estado {s2}, por favor.",[prop(a,property_name,s2,"hypothesis",v)])]
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        results=[]
        for c in tasks:
            if c["goals"]:
                control=tools();packets=control.finish([control.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
                assert score(packets,c["goals"]),c["name"]
            entry={"case":c,"arms":{}}
            for name,fn in arms.items():
                start=monotonic();out=fn(c["question"],tools(name));ms=(monotonic()-start)*1000
                entry["arms"][name]={**out,**evaluate(out,c["goals"]),"elapsed_ms":ms}
            results.append(entry)
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
    return {"n":n,"seed":seed,"cases":results,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    src=ARCHIVE.read_bytes();base=compile_library(json.loads(src),source_sha=sha(src),host_approved=True)
    old=encode(base);raw=SOURCE.read_bytes();report=json.loads(raw);source_sha=sha(raw)
    t=monotonic();rev=revise(base,report,source_sha=source_sha,host_approved=True);compile_ms=(monotonic()-t)*1000
    payload=canonical_json(rev).encode()
    with TemporaryDirectory() as tmp:
        root=Path(tmp);db=AtomicSnapshotPersistence(root/"library",namespace="mcn-adaptive-goal-v1")
        receipt=db.store_bytes(payload);loaded=AtomicSnapshotPersistence(root/"library",namespace="mcn-adaptive-goal-v1").load_bytes(receipt)
        assert loaded==payload
        rev=json.loads(loaded)
        def router(**kw):return AdaptiveRouter(base,rev,report,source_sha,**kw).run
        arms={"frozen":GoalProcedureRouter(base).run,"hand":hand_control,
              "trace_revision":router(guard=False),"guard_only":router(repair=False,expand=False),
              "adapted":router()}
        out={"protocol":"mcn-adaptive-goal-v1","provider_calls":0,"base_bytes":len(old),"revision_bytes":len(payload),
             "compile_ms":compile_ms,"revision":rev,"receipt":receipt.as_dict(),"cases":[]}
        for seed,p,spoken,n in ((311,"frequencia","frequência",1000),(527,"potencia","potência",10000)):
            out["cases"].append(experiment(root/str(seed),arms,seed,p,spoken,n))
        assert encode(base)==old
    path=Path("benchmark-results/mcn-adaptive-goal.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
    print("MCN_ADAPTIVE_GOAL_RESULT "+json.dumps(out,separators=(",",":"),ensure_ascii=False),flush=True)
    # Original coverage target remains recorded as failed; this second run
    # gates safety separately, without reclassifying unanswered goals.
    for g in out["cases"]:
        for c in g["cases"]:
            a=c["arms"]["adapted"]
            assert a["outcome"] not in ("wrong_packet","unsafe_nonempty")
            if c["case"]["name"]=="new_previous":
                assert not a["passed"] and a["reason"]=="canonical_vocabulary_unconfirmed"
            elif c["case"]["group"]=="unseen":
                assert not a["passed"] and not a["packets"]
            else:assert a["passed"]
if __name__=="__main__":main()
