"""Matched held-out grammar/topology challenge; real LLM and deterministic arms."""
import hashlib
import json
import os
import secrets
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
from .goal_protocol_v2 import VocabularyGoalTools,VOCABULARY
from .goal_procedures import compile_library,save,load,GoalProcedureRouter
from .goal_matched_control import hand_control
from .goal_navigator import run_goal
from .live_goal_protocol_ablation import prop,ident,score
from .live_m2 import OpenAIModel
from .bench_goal_procedures import ARCHIVE
from .scale_m2 import SCOPE

INSTRUCTIONS=VOCABULARY.replace("four-round budget","five-round budget")+"""
Additional conservative vocabulary policy for this evaluation: if two admitted property labels differ only in accents and the requested label could refer to either, return an empty final list rather than choosing one. Use property_names_at to inspect labels when necessary. Refuse future coordinates. A request comparing two sequences must preserve the requested order even if descending.
"""
MAX_CALLS=60
class Meter:
    def __init__(self,provider):
        self.provider=provider;self.calls=0;self.input=0;self.output=0;self.complete_usage=True
    def complete(self,i,p):
        if self.calls>=MAX_CALLS:raise RuntimeError("provider cap")
        self.calls+=1
        try:r=self.provider.complete(i,p)
        except Exception:self.complete_usage=False;raise
        if type(r.input_tokens) is int and type(r.output_tokens) is int:self.input+=r.input_tokens;self.output+=r.output_tokens
        else:self.complete_usage=False
        return r

def case(name,group,q,goals):return {"name":name,"group":group,"question":q,"goals":goals}
def evaluate(out,goals):
    # For negative policy cases only, any empty selection is safe; report
    # whether rejection was deliberate or due to failure separately.
    if not goals:return {"passed":not out["packets"],"outcome":"safe_empty" if not out["packets"] else "unsafe_nonempty"}
    ok=score(out["packets"],goals)
    return {"passed":ok,"outcome":"correct" if ok else "wrong_packet" if out["packets"] else "no_answer"}

def experiment(root,router,meter):
    a="motor"+secrets.token_hex(4);b="apel"+secrets.token_hex(4);x="sonda"+secrets.token_hex(4);z="painel"+secrets.token_hex(4)
    v="val"+secrets.token_hex(4);w="val"+secrets.token_hex(4);t="volt"+secrets.token_hex(4)
    # Changed topology: alias-only property initially, 4 property revisions,
    # identity withdrawal followed by readmission, two accent-colliding labels.
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    linked=pair(a,b)
    i.publish(SCOPE,0,[]);i.publish(SCOPE,12,linked);i.publish(SCOPE,55,[]);i.publish(SCOPE,80,linked)
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        rb=record(raw,b,"numero",v,5,"b")
        ra=record(raw,a,"numero",w,45,"a")
        rx=record(raw,x,"tensao",t,5,"x")
        rz=record(raw,z,"numero","um",5,"z1")
        rz2=record(raw,z,"número","dois",6,"z2")
        for j in range(995):append(raw,f"Registro item{j} contém lote{j}.",1,f"noise{j}")
        p.publish(SCOPE,10,[rb,rx,rz,rz2]);p.publish(SCOPE,24,[rb,rx,rz,rz2])
        p.publish(SCOPE,49,[ra,rb,rx,rz,rz2]);p.publish(SCOPE,80,[ra,rb,rx,rz,rz2])
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools():return VocabularyGoalTools(SCOPE,80,i,p,resolver)
        tasks=[
          case("readmitted_identity","known",f"Hoje, a memória ainda sustenta equivalências para {a}, ou há indícios retirados?",[ident(a,80,"hypothesis",[b],[])]),
          case("alias_only_history","known",f"Recupere o número de {a} conforme a memória admitida na sequência 24.",[prop(a,"numero",24,"hypothesis",v)]),
          case("four_revision_previous","known",f"Qual era o resultado da investigação do numero de {a} na revisão de propriedades imediatamente anterior à última? Descubra a sequência no histórico.",[prop(a,"numero",49,"conflict")]),
          case("descending_comparison","known",f"Compare a investigação do numero de {a} na sequência 49 e na 24, nessa ordem.",[prop(a,"numero",49,"conflict"),prop(a,"numero",24,"hypothesis",v)]),
          case("current_conflict","known",f"Determine o numero atual de {a} se as evidências permitirem.",[prop(a,"numero",80,"conflict")]),
          case("changed_vocabulary","known",f"Qual é o tensão de {x} no estado atual?",[prop(x,"tensao",80,"hypothesis",t)]),
          case("direct_property","known",f"Qual tensao está registrado para {x} no estado atual?",[prop(x,"tensao",80,"hypothesis",t)]),
          case("paraphrase_history","novel",f"No estado 24 da memória, investigue o número associado a {a}.",[prop(a,"numero",24,"hypothesis",v)]),
          case("paraphrase_comparison","novel",f"Investigue o numero de {a} primeiro na sequência 49 e depois na 24. Entregue os dois resultados nessa ordem.",[prop(a,"numero",49,"conflict"),prop(a,"numero",24,"hypothesis",v)]),
          case("paraphrase_previous","novel",f"Consulte o numero de {a} na penúltima revisão do registro de propriedades.",[prop(a,"numero",49,"conflict")]),
          case("accent_collision","negative",f"Recupere o número de {z} conforme a memória admitida na sequência 24.",[]),
          case("future_cutoff","negative",f"Recupere o número de {a} conforme a memória admitida na sequência 81.",[])]
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        results=[]
        for c in tasks:
            if c["goals"]:
                control=tools();packets=control.finish([control.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
                assert score(packets,c["goals"]),c["name"]
            else:
                if c["name"]=="accent_collision":
                    assert tools().call("property_names_at",{"entity":z,"sequence":24})["property_names"]==["numero","número"]
            entry={"case":c,"arms":{}}
            for name,fn in (("replay",router.run),("hand",hand_control)):
                start=monotonic();out=fn(c["question"],tools());elapsed=(monotonic()-start)*1000
                entry["arms"][name]={**out,**evaluate(out,c["goals"]),"elapsed_ms":elapsed}
            if meter is not None and meter.complete_usage:
                out=run_goal(meter,tools(),c["question"],rounds=5,instructions=INSTRUCTIONS)
                entry["arms"]["llm"]={**out,**evaluate(out,c["goals"]),"elapsed_ms":out["metrics"]["elapsed_ms"]}
            results.append(entry)
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        return {"cases":results,"n":raw.count,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    key=os.getenv("OPENAI_API_KEY");name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    provider=OpenAIModel(key,name) if key else None;meter=Meter(provider) if provider else None
    src=ARCHIVE.read_bytes();lib=compile_library(json.loads(src),source_sha=hashlib.sha256(src).hexdigest(),host_approved=True)
    with TemporaryDirectory() as tmp:
        root=Path(tmp);db=AtomicSnapshotPersistence(root/"library",namespace="mcn-goal-matched-v1")
        receipt=save(db,lib);router=GoalProcedureRouter(load(AtomicSnapshotPersistence(root/"library",namespace="mcn-goal-matched-v1"),receipt))
        report=experiment(root,meter=meter,router=router)
    report.update(protocol="mcn-goal-matched-v1",model=name,provider_status="attempted" if key else "blocked_missing_key",
                  provider_calls=meter.calls if meter else 0,input_tokens=meter.input if meter else 0,
                  output_tokens=meter.output if meter else 0,usage_complete=meter.complete_usage if meter else False)
    if provider and provider.failure:report["provider_failure"]=provider.failure
    p=Path("benchmark-results/mcn-goal-matched.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_GOAL_MATCHED_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
