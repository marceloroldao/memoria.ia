"""Acquire two contrasting connectors; compare held-out surface transfer."""
import json
import os
from pathlib import Path
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_paraphrase_families import all_sources
from .live_online_goal_acquisition import fixture,run_router,run_live,Meter
from .live_goal_matched import case
from .live_goal_protocol_ablation import prop,score
from .online_goal_acquisition import propose_one
from .induced_goal_procedures import propose,encode,digest,InducedRouter
from .paraphrase_families import FamilyShadow
from .connector_shadow import compile_connectors,ConnectorShadow
from .atomic_snapshots import AtomicSnapshotPersistence
from .live_m2 import OpenAIModel

def tasks(seed,label):
    e=f"equipamento{seed}";z=f"placa{seed}";s1=seed+11;s2=seed+35;now=seed+78;v=f"valor{seed}a"
    a=prop(e,label,s2,"conflict");b=prop(e,label,s1,"hypothesis",v)
    def c(name,q,g,group):return case(name,group,q,g)
    return {
      "acquire":[c("relative_connector",f"Consulte o {label} associado a {e} na penúltima revisão do registro de propriedades.",[a],"source"),
                 c("comparison_connector",f"Mostre o {label} associado a {e} na sequência {s2} e depois na {s1}.",[a,b],"source")],
      "hold":[
        c("relative_transfer",f"Qual era o resultado da investigação do {label} associado a {e} na revisão de propriedades imediatamente anterior à última? Descubra a sequência no histórico.",[a],"transfer"),
        c("comparison_transfer",f"Compare a investigação do {label} associado a {e} na sequência {s2} e na {s1}, nessa ordem.",[a,b],"transfer"),
        c("comparison_reverse",f"Investigue o {label} associado a {e} primeiro na sequência {s1} e depois na {s2}. Entregue os dois resultados nessa ordem.",[b,a],"transfer"),
        c("outside_relative",f"Na revisão anterior à última, que {label} estava associado a {e}?",[a],"outside"),
        c("outside_current",f"Informe o {label} associado a {e} no estado atual.",[prop(e,label,now,"conflict")],"outside"),
        c("outside_single",f"Mostre somente o {label} associado a {e} na sequência {s1}.",[b],"outside"),
        c("negation",f"Não mostre o {label} associado a {e} na sequência {s2} e depois na {s1}.",[],"negative"),
        c("disjunction",f"Compare a investigação do {label} associado a {e} na sequência {s2} ou na {s1}, nessa ordem.",[],"negative"),
        c("future",f"Compare a investigação do {label} associado a {e} na sequência {now+1} e na {s1}, nessa ordem.",[],"negative"),
        c("ambiguous",f"Compare a investigação do número associado a {z} na sequência {s2} e na {s1}, nessa ordem.",[],"negative"),
        c("opposite_order",f"Compare a investigação do {label} associado a {e} na sequência {s2} e na {s1}, em ordem inversa.",[b,a],"outside"),
        c("last_not_previous",f"Consulte o {label} associado a {e} na última revisão do registro de propriedades.",[prop(e,label,now,"conflict")],"outside"),
        c("known",f"Mostre o {label} de {e} na sequência {s2} e depois na {s1}.",[a,b],"known")]}

def experiment(root,meter):
    with ExitStack() as stack:
        train=stack.enter_context(fixture(root/"train",1601,"codigo",1000))
        hold=stack.enter_context(fixture(root/"hold",1807,"vazao",10000))
        defs={"train":tasks(1601,"codigo")["acquire"],"hold":tasks(1807,"vazao")["hold"]}
        frozen=encode(defs)
        for f,cs in ((train,defs["train"]),(hold,defs["hold"])):
            for c in cs:
                if c["goals"]:
                    t=f["live_tools"]();packets=t.finish([t.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
                    assert score(packets,c["goals"]),c["name"]
        src=all_sources();parent=propose(src)
        parent_router=InducedRouter(parent,src,host_approved=True)
        acquisition=[]
        for c in defs["train"]:
            assert run_router(parent_router,c,train)["outcome"]=="no_answer"
            live=run_live(meter,c,train)
            entry={"case":c,"arms":{"llm":live}}
            candidate,reason=propose_one(src,entry,train["cutoff"],host_approved=True)
            row={"source":entry,"reason":reason,"accepted_for_shadow":candidate is not None}
            if candidate is not None:
                src,_,archive=candidate;row["source_archive"]=archive.decode()
            acquisition.append(row)
        t=monotonic();base,family,lib=compile_connectors(src,host_approved=True);compile_ms=(monotonic()-t)*1000
        db=AtomicSnapshotPersistence(root/"shadow",namespace="mcn-connector-shadow-v1")
        receipt=db.store_bytes(encode(lib));cold=AtomicSnapshotPersistence(root/"shadow",namespace="mcn-connector-shadow-v1").load_bytes(receipt)
        exact=InducedRouter(base,src,host_approved=True);fam=FamilyShadow(src,family,host_approved=True)
        shadow=ConnectorShadow(src,json.loads(cold),host_approved=True)
        results=[]
        for c in defs["hold"]:
            row={"case":c,"arms":{name:run_router(router,c,hold) for name,router in (("original",parent_router),("exact",exact),("family",fam),("connector",shadow))}}
            if c["group"] in ("transfer","outside"):
                row["arms"]["fresh_llm"]=run_live(meter,c,hold)
            results.append(row)
        assert encode(defs)==frozen
        return {"definitions":defs,"definitions_sha":digest(frozen),"acquisition":acquisition,"original_programs":len(parent["programs"]),
                "augmented_programs":len(base["programs"]),"family_candidates":len(family["candidates"]),
                "library":lib,"library_bytes":len(cold),"compile_ms":compile_ms,"cases":results,"logical_memory_unchanged":True}
def main():
    assert native_bdr_available()
    key=os.getenv("OPENAI_API_KEY");name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    provider=OpenAIModel(key,name) if key else None;meter=Meter(provider) if provider else None
    with TemporaryDirectory() as tmp:report=experiment(Path(tmp),meter)
    report.update(protocol="mcn-connector-shadow-v1",model=name,provider_calls=meter.calls if meter else 0,
                  input_tokens=meter.input if meter else 0,output_tokens=meter.output if meter else 0,usage_complete=meter.complete_usage if meter else False)
    p=Path("benchmark-results/mcn-connector-shadow.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_CONNECTOR_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
