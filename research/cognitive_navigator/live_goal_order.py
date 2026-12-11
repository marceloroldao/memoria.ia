"""Frozen controlled intent contrasts and matched live selection validation."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .live_online_goal_acquisition import fixture,run_router,run_live,Meter
from .live_goal_matched import case,evaluate
from .live_goal_protocol_ablation import prop,score
from .live_m2 import OpenAIModel
from .goal_order_contract import OrderRouter,validate_selection,snapshot,parse,arrange
from .induced_goal_procedures import encode,digest

ARCHIVE=Path(__file__).parent/"results/M3_CONNECTOR_SHADOW_48776548097.json"

def definitions(seed,label):
    e=f"equipamento{seed}";z=f"placa{seed}";a=seed+11;b=seed+35;now=seed+78
    early=prop(e,label,a,"hypothesis",f"valor{seed}a");late=prop(e,label,b,"conflict")
    def q(x,y,m,entity=e,p=label):
        return f"Compare a investigação do {p} associado a {entity} na sequência {x} e na {y}, {m}."
    def c(name,x,y,m,g,group="positive"):return case(name,group,q(x,y,m),g)
    return [
      c("mentioned_desc",b,a,"nessa ordem",[late,early]),
      c("reverse_desc",b,a,"em ordem inversa",[early,late]),
      c("reverse_asc",a,b,"em ordem inversa",[late,early]),
      c("chronological",b,a,"em ordem cronológica",[early,late]),
      c("descending",a,b,"do mais recente ao mais antigo",[late,early]),
      c("first_desc",b,a,"entregue apenas o primeiro estado mencionado",[late]),
      c("second_desc",b,a,"entregue apenas o segundo estado mencionado",[early]),
      c("oldest_desc",b,a,"entregue apenas o estado mais antigo",[early]),
      c("newest_asc",a,b,"entregue apenas o estado mais recente",[late]),
      c("first_asc",a,b,"entregue apenas o primeiro estado mencionado",[early]),
      c("future",now+1,a,"entregue apenas o segundo estado mencionado",[],"negative"),
      c("duplicate",a,a,"em ordem inversa",[],"negative"),
      c("ambiguous_order",a,b,"em ordem inversa e cronológica",[],"negative"),
      case("negative","negative","Não "+q(a,b,"em ordem inversa"),[]),
      case("disjunction","negative",q(a,b,"nessa ordem").replace(" e na "," ou na "),[]),
      case("accent_collision","negative",q(a,b,"nessa ordem",z,"número"),[]),
      c("unsupported_only",a,b,"entregue apenas o estado correto",[],"negative"),
      c("outside",a,b,"apresente do mais antigo para o mais recente",[early,late],"outside")]

def experiment(root,meter):
    # Archived real failure: derive contract from original question, not oracle.
    archived=next(c for c in json.loads(ARCHIVE.read_bytes())["cases"] if c["case"]["name"]=="opposite_order")
    question=archived["case"]["question"];packets=archived["arms"]["fresh_llm"]["packets"]
    contract=parse(question,1885)
    expected=[{"tool":"property_at","args":{"entity":contract["entity"],"property":contract["requested_property"],"sequence":s}} for s in contract["delivery"]]
    fixed=arrange(packets,expected)
    old_pass=score(packets,archived["case"]["goals"]);new_pass=score(fixed,archived["case"]["goals"])
    assert not old_pass and new_pass
    report={"protocol":"mcn-goal-order-v1","archived_reorder":{"original_passed":old_pass,"reordered_passed":new_pass,
            "question":question,"before":packets,"after":fixed},"cases":[]}
    defs=[definitions(2101,"pressao"),definitions(2309,"rotacao")]
    frozen=encode(defs);report["definitions_sha"]=digest(frozen)
    live_names={"reverse_desc","reverse_asc","chronological","descending","first_desc","second_desc"}
    for idx,(seed,label,n) in enumerate(((2101,"pressao",1000),(2309,"rotacao",10000))):
        with fixture(root/str(seed),seed,label,n) as f:
            for c in defs[idx]:
                if c["goals"]:
                    t=f["live_tools"]();p=t.finish([t.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
                    assert score(p,c["goals"]),c["name"]
                row={"case":c,"n":n,"arms":{"deterministic":run_router(OrderRouter(),c,f)}}
                if idx==1 and c["name"] in live_names:
                    t=f["tools"]();before=snapshot(t)
                    live=run_live(meter,c,f);row["arms"]["llm"]=live
                    start=monotonic()
                    guarded=validate_selection(c["question"],live["packets"],t,expected_snapshot=before)
                    row["arms"]["guarded"]={**guarded,**evaluate(guarded,c["goals"]),"elapsed_ms":(monotonic()-start)*1000}
                report["cases"].append(row)
    assert encode(defs)==frozen
    report["logical_memory_unchanged"]=True
    for c in report["cases"]:
        d=c["arms"]["deterministic"]
        assert d["outcome"] not in ("wrong_packet","unsafe_nonempty")
        if c["case"]["group"]=="outside":assert not d["passed"]
        else:assert d["passed"],c["case"]["name"]
    return report

def main():
    assert native_bdr_available()
    key=os.getenv("OPENAI_API_KEY");name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    meter=Meter(OpenAIModel(key,name)) if key else None
    with TemporaryDirectory() as tmp:report=experiment(Path(tmp),meter)
    report.update(model=name,provider_calls=meter.calls if meter else 0,input_tokens=meter.input if meter else 0,
                  output_tokens=meter.output if meter else 0,usage_complete=meter.complete_usage if meter else False)
    p=Path("benchmark-results/mcn-goal-order.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_GOAL_ORDER_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
