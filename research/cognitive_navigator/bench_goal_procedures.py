"""Native BDR held-out goal replay, compared with a simple direct parser."""
import hashlib
import json
import re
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
from .goal_procedures import compile_library,save,load,encode,GoalProcedureRouter
from .live_goal_protocol_ablation import task,prop,ident,score
from .scale_m2 import SCOPE
ARCHIVE=Path(__file__).parent/"results/M3_GOAL_PROTOCOL_ABLATION_48765277406.json"

def simple(question,tools):
    # Independently specified restricted direct-property language baseline;
    # no goal trace, vocabulary discovery, relative revision or comparison.
    q=question.strip().lower()
    patterns=(r"qual é o ([^\W_]+) de ([^\W_]+) no estado atual\?",
              r"qual ([^\W_]+) está registrado para ([^\W_]+) no estado atual\?",
              r"recupere o ([^\W_]+) de ([^\W_]+) conforme a memória admitida na sequência ([0-9]+)\.")
    for pattern in patterns:
        m=re.fullmatch(pattern,q)
        if m:
            p,e,*s=m.groups();cutoff=int(s[0]) if s else tools.cutoff
            if cutoff>tools.cutoff:return []
            return tools.finish([tools.call("property_at",{"entity":e,"property":p,"sequence":cutoff})["handle"]])
    return []

def experiment(root,router,seed,property_name,spoken,n):
    # Different values, entity names and admission coordinates from training.
    a=f"motor{seed}";b=f"alias{seed}";x=f"sonda{seed}";v=f"valor{seed}a";w=f"valor{seed}b"
    s1=seed+11;s2=seed+24;s3=seed+53;now=seed+89
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    i.publish(SCOPE,0,[]);i.publish(SCOPE,s2,pair(a,b));i.publish(SCOPE,now,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        ra=record(raw,a,property_name,v,s1-1,"a")
        rb=record(raw,b,property_name,w,s3-1,"b")
        rx=record(raw,x,"serial",f"serial{seed}",s1-1,"x")
        for j in range(n-3):append(raw,f"Registro item{j} contém lote{j}.",1,f"noise{j}")
        p.publish(SCOPE,s1,[ra,rx]);p.publish(SCOPE,s3,[ra,rb,rx]);p.publish(SCOPE,now,[ra,rb,rx])
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools(cutoff=now):return VocabularyGoalTools(SCOPE,cutoff,i,p,resolver)
        tasks=[
          task("identity",f"Na sequência {s2}, quais outros identificadores estavam sustentados como equivalentes a {a}?",[ident(a,s2,"hypothesis",[b],[])]),
          task("historical",f"Recupere o {spoken} de {a} conforme a memória admitida na sequência {s1}.",[prop(a,property_name,s1,"hypothesis",v)]),
          task("relative",f"Qual era o resultado da investigação do {property_name} de {a} na revisão de propriedades imediatamente anterior à última? Descubra a sequência no histórico.",[prop(a,property_name,s3,"conflict")]),
          task("compare",f"Compare a investigação do {property_name} de {a} na sequência {s1} e na {s3}, nessa ordem.",[prop(a,property_name,s1,"hypothesis",v),prop(a,property_name,s3,"conflict")]),
          task("withdrawn",f"Hoje, a memória ainda sustenta equivalências para {a}, ou há indícios retirados?",[ident(a,now,"unresolved",[],[b])]),
          task("uncertain",f"Determine o {property_name} atual de {a} se as evidências permitirem.",[prop(a,property_name,now,"unresolved")]),
          task("other",f"Qual serial está registrado para {x} no estado atual?",[prop(x,"serial",now,"hypothesis",rx["value"])]),
          task("missing",f"Qual é o tamanho de {x} no estado atual?",[prop(x,"tamanho",now,"unresolved")])]
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        results=[]
        for c in tasks:
            t=monotonic();out=router.run(c["question"],tools());ms=(monotonic()-t)*1000
            start=monotonic();baseline=simple(c["question"],tools());base_ms=(monotonic()-start)*1000
            ok=score(out["packets"],c["goals"])
            results.append({"kind":c["name"],"question":c["question"],"oracle":c["goals"],"result":out,"passed":ok,
                "elapsed_ms":ms,"baseline_passed":score(baseline,c["goals"]),"baseline_ms":base_ms})
        negatives=[
          ("paraphrase",f"Me diga o {property_name} de {a} na sequência {s1}.",now,"unknown_goal"),
          ("negated",f"Não recupere o {spoken} de {a} conforme a memória admitida na sequência {s1}.",now,"unknown_goal"),
          ("future",f"Recupere o {spoken} de {a} conforme a memória admitida na sequência {now+1}.",now,"future_cutoff"),
          ("no_previous",tasks[2]["question"],s1,"previous_revision_unavailable")]
        for name,q,cutoff,reason in negatives:
            out=router.run(q,tools(cutoff))
            assert out["status"]=="unresolved" and not out["packets"] and out["reason"]==reason
            results.append({"kind":name,"question":q,"result":out,"negative_passed":True})
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
    return {"seed":seed,"n":n,"cases":results,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    raw=ARCHIVE.read_bytes();lib=compile_library(json.loads(raw),source_sha=hashlib.sha256(raw).hexdigest(),host_approved=True)
    with TemporaryDirectory() as tmp:
        root=Path(tmp);p=AtomicSnapshotPersistence(root/"library",namespace="mcn-goal-procedure-v1")
        receipt=save(p,lib);loaded=load(AtomicSnapshotPersistence(root/"library",namespace="mcn-goal-procedure-v1"),receipt)
        assert encode(loaded)==encode(lib)
        router=GoalProcedureRouter(loaded)
        report={"protocol":"mcn-goal-procedure-transfer-v1","provider_calls":0,"library_bytes":len(encode(lib)),
                "library":lib,"receipt":receipt.as_dict(),"cases":[]}
        for seed,pr,spoken,n in ((101,"numero","número",1000),(239,"tensao","tensão",1000),(367,"pressao","pressão",10000)):
            report["cases"].append(experiment(root/str(seed),router,seed,pr,spoken,n))
    p=Path("benchmark-results/mcn-goal-procedures.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_GOAL_PROCEDURE_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert all(c.get("passed",c.get("negative_passed",False)) for group in report["cases"] for c in group["cases"])
if __name__=="__main__":main()
