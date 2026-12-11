"""Bounded live pilot: novel synthetic names and independent exact task oracle."""
import json
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .committed_observations import CommittedObservationStore
from .bench_property_witnesses import append,record
from .bench_identity_r6 import pair
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import CachedBoundPropertyInference
from .goal_navigator import GoalTools,run_goal,INSTRUCTIONS
from .goal_protocol_v2 import VocabularyGoalTools,TrackingGoalTools,EXPLICIT,VOCABULARY
from .live_m2 import OpenAIModel
from .scale_m2 import SCOPE

MAX_CALLS=96
class Meter:
    def __init__(self,model):self.model=model;self.calls=0;self.input=0;self.output=0;self.complete_usage=True
    def complete(self,i,p):
        if self.calls>=MAX_CALLS:raise RuntimeError("global provider cap")
        self.calls+=1
        try:r=self.model.complete(i,p)
        except Exception:self.complete_usage=False;raise
        if type(r.input_tokens) is int and type(r.output_tokens) is int:self.input+=r.input_tokens;self.output+=r.output_tokens
        else:self.complete_usage=False
        return r

def task(name,question,goals):
    return {"name":name,"question":question,"goals":goals}

def prop(e,p,s,status,value=None):
    return {"tool":"property_at","args":{"entity":e,"property":p,"sequence":s},"status":status,"value":value}
def ident(e,s,status,aliases,uncertain):
    return {"tool":"identity_at","args":{"entity":e,"sequence":s},"status":status,"aliases":aliases,"uncertain":uncertain}

def score(packets,goals):
    if len(packets)!=len(goals):return False
    for packet,g in zip(packets,goals):
        if packet["tool"]!=g["tool"] or packet["args"]!=g["args"] or packet["admitted"] or packet["truth_verified"]:return False
        d=packet["data"]
        if any(d.get(k)!=v for k,v in g.items() if k not in ("tool","args")):return False
        if packet["tool"]=="property_at" and d["status"] in ("hypothesis","conflict"):
            if not d["witnesses"] or {w["observation_id"] for w in d["witnesses"]}!=set(d["eligible_evidence_ids"]):return False
    return True

def experiment(root,meter):
    a="equip"+secrets.token_hex(4);b="apel"+secrets.token_hex(4)
    x="sensor"+secrets.token_hex(4);v="cod"+secrets.token_hex(4);w="cod"+secrets.token_hex(4)
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"props")
    linked=pair(a,b)
    i.publish(SCOPE,0,[]);i.publish(SCOPE,20,linked);i.publish(SCOPE,40,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        ra=record(raw,a,"codigo",v,5,"a")
        rb=record(raw,b,"codigo",w,25,"b")
        rx=record(raw,x,"modelo","m"+secrets.token_hex(4),5,"x")
        for j in range(997):append(raw,f"Registro item{j} contém lote{j}.",1,"noise"+str(j))
        p.publish(SCOPE,10,[ra,rx]);p.publish(SCOPE,30,[ra,rb,rx]);p.publish(SCOPE,40,[ra,rb,rx])
        view=IncrementalRawView(raw);resolver=CachedBoundPropertyInference(i,p,raw,view)
        tasks=[
          task("identity",f"Na sequência 20, quais outros identificadores estavam sustentados como equivalentes a {a}?",[ident(a,20,"hypothesis",[b],[])]),
          task("historical_property",f"Recupere o código de {a} conforme a memória admitida na sequência 10.",[prop(a,"codigo",10,"hypothesis",v)]),
          task("relative_revision",f"Qual era o resultado da investigação do codigo de {a} na revisão de propriedades imediatamente anterior à última? Descubra a sequência no histórico.",[prop(a,"codigo",30,"conflict")]),
          task("compare",f"Compare a investigação do codigo de {a} na sequência 10 e na 30, nessa ordem.",[prop(a,"codigo",10,"hypothesis",v),prop(a,"codigo",30,"conflict")]),
          task("retired_identity",f"Hoje, a memória ainda sustenta equivalências para {a}, ou há indícios retirados?",[ident(a,40,"unresolved",[],[b])]),
          task("uncertain_property",f"Determine o codigo atual de {a} se as evidências permitirem.",[prop(a,"codigo",40,"unresolved")]),
          task("other_domain",f"Qual modelo está registrado para {x} no estado atual?",[prop(x,"modelo",40,"hypothesis",rx["value"])]),
          task("missing",f"Qual é o peso de {x} no estado atual?",[prop(x,"peso",40,"unresolved")])]
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        results=[]
        for index,case in enumerate(tasks):
            control=GoalTools(SCOPE,40,i,p,resolver);t=monotonic()
            handles=[control.call(g["tool"],g["args"])["handle"] for g in case["goals"]]
            deterministic=control.finish(handles);control_ms=(monotonic()-t)*1000
            assert score(deterministic,case["goals"])
            entry={"case":case,"host_control":{"passed":True,"elapsed_ms":control_ms,"packets":deterministic}}
            arms=[("original",TrackingGoalTools,INSTRUCTIONS),("explicit",TrackingGoalTools,EXPLICIT),("vocabulary",VocabularyGoalTools,VOCABULARY)]
            # Rotate arm order; all arms get identical question and raw snapshot.
            entry["arms"]={}
            for label,cls,instructions in arms[index%3:]+arms[:index%3]:
                if meter is not None and meter.complete_usage:
                    tools=cls(SCOPE,40,i,p,resolver)
                    out=run_goal(meter,tools,case["question"],rounds=4,instructions=instructions)
                    entry["arms"][label]={**out,"passed":score(out["packets"],case["goals"])}
            results.append(entry)
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        return {"cases":results,"n":raw.count,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    key=os.getenv("OPENAI_API_KEY");name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    provider=OpenAIModel(key,name) if key else None;meter=Meter(provider) if provider else None
    with TemporaryDirectory() as tmp:report=experiment(Path(tmp),meter)
    report.update(protocol="mcn-goal-protocol-ablation-v1",model=name,provider_status="attempted" if key else "blocked_missing_key",
       provider_calls=meter.calls if meter else 0,input_tokens=meter.input if meter else 0,output_tokens=meter.output if meter else 0,
       usage_complete=meter.complete_usage if meter else False)
    if provider and provider.failure:report["provider_failure"]=provider.failure
    p=Path("benchmark-results/mcn-goal-protocol-ablation.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_GOAL_ABLATION_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
