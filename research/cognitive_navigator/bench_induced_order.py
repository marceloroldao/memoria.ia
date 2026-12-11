"""Archived demonstrations plus six discriminating host-oracle examples."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .live_online_goal_acquisition import fixture,run_router
from .live_goal_matched import case
from .live_goal_protocol_ablation import prop,score
from .goal_order_contract import OrderRouter
from .induced_order_operators import observation,compile_operators,InducedOrderRouter
from .induced_goal_procedures import encode,digest
from .atomic_snapshots import AtomicSnapshotPersistence

ARCHIVE=Path(__file__).parent/"results/M3_GOAL_ORDER_48777338968.json"

def question(e,label,a,b,modifier):
    return f"Compare a investigação do {label} associado a {e} na sequência {a} e na {b}, {modifier}."

def goals(seed,label):
    e=f"equipamento{seed}";a=seed+11;b=seed+35
    return e,a,b,prop(e,label,a,"hypothesis",f"valor{seed}a"),prop(e,label,b,"conflict")

def extra_definitions(seed,label):
    e,a,b,early,late=goals(seed,label)
    # Explicit independent teacher labels, never call OrderRouter/parse here.
    return [case(name,"teacher",question(e,label,x,y,m),g) for name,x,y,m,g in (
        ("mentioned_asc",a,b,"nessa ordem",[early,late]),
        ("chronological_asc",a,b,"em ordem cronológica",[early,late]),
        ("descending_desc",b,a,"do mais recente ao mais antigo",[late,early]),
        ("second_asc",a,b,"entregue apenas o segundo estado mencionado",[late]),
        ("oldest_asc",a,b,"entregue apenas o estado mais antigo",[early]),
        ("newest_desc",b,a,"entregue apenas o estado mais recente",[late]))]

def hold_definitions(seed,label):
    e,a,b,early,late=goals(seed,label);z=f"placa{seed}";now=seed+78
    rows=[]
    for name,m,asc,desc in (
        ("mentioned","nessa ordem",[early,late],[late,early]),
        ("reverse","em ordem inversa",[late,early],[early,late]),
        ("ascending","em ordem cronológica",[early,late],[early,late]),
        ("descending","do mais recente ao mais antigo",[late,early],[late,early]),
        ("first","entregue apenas o primeiro estado mencionado",[early],[late]),
        ("second","entregue apenas o segundo estado mencionado",[late],[early]),
        ("oldest","entregue apenas o estado mais antigo",[early],[early]),
        ("newest","entregue apenas o estado mais recente",[late],[late])):
        rows.append(case(name+"_asc","positive",question(e,label,a,b,m),asc))
        rows.append(case(name+"_desc","positive",question(e,label,b,a,m),desc))
    rows.extend([
      case("future","negative",question(e,label,a,now+1,"nessa ordem"),[]),
      case("duplicate","negative",question(e,label,a,a,"em ordem inversa"),[]),
      case("negation","negative","Não "+question(e,label,a,b,"em ordem inversa"),[]),
      case("ambiguous","negative",question(e,label,a,b,"em ordem inversa e cronológica"),[]),
      case("accent_collision","negative",question(z,"número",a,b,"nessa ordem"),[]),
      case("unsupported","negative",question(e,label,a,b,"entregue o estado correto"),[]),
      case("outside","outside",question(e,label,b,a,"do mais antigo para o mais recente"),[early,late])])
    return rows

def direct(f,c):
    t=f["live_tools"]()
    packets=t.finish([t.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
    assert score(packets,c["goals"]),c["name"]
    return {"packets":packets,"trace":t.trace}

def experiment(root):
    raw=ARCHIVE.read_bytes();report=json.loads(raw);h=digest(raw)
    archive=[];live=[];excluded=0
    for idx,c in enumerate(report["cases"]):
        if c["case"]["group"]!="positive":continue
        a=c["arms"]["deterministic"];cutoff=a["contract"]["cutoff"]
        archive.append(observation(c["case"],a,cutoff,{"sha":h,"ordinal":idx,"arm":"deterministic"}))
        if "llm" in c["arms"]:
            try:live.append(observation(c["case"],c["arms"]["llm"],cutoff,{"sha":h,"ordinal":idx,"arm":"llm"}))
            except ValueError:excluded+=1
    one=list({e["modifier"]:e for e in reversed(archive)}.values())
    teacher=extra_definitions(2501,"corrente")
    hold=[hold_definitions(2701,"frequencia"),hold_definitions(2903,"potencia")]
    frozen=encode({"teacher":teacher,"hold":hold})
    demonstrations=[];more=[]
    with fixture(root/"teacher",2501,"corrente",1000) as f:
        for i,c in enumerate(teacher):
            out=direct(f,c)
            row={"case":c,"result":out,"cutoff":f["cutoff"]}
            demonstrations.append(row)
            more.append(observation(c,out,f["cutoff"],{"sha":digest(encode(row)),"ordinal":i,"arm":"host_oracle"}))
    stages={"one":one,"archive":archive,"live_only":live,"contrast":archive+more}
    libraries={k:compile_operators(v) for k,v in stages.items()}
    db=AtomicSnapshotPersistence(root/"operators",namespace="mcn-induced-order-v1")
    receipt=db.store_bytes(encode(libraries["contrast"]))
    cold=AtomicSnapshotPersistence(root/"operators",namespace="mcn-induced-order-v1").load_bytes(receipt)
    assert cold==encode(libraries["contrast"])
    routers={k:InducedOrderRouter(lib,stages[k],host_approved=True) for k,lib in libraries.items()}
    routers["contrast"]=InducedOrderRouter(json.loads(cold),stages["contrast"],host_approved=True)
    routers["manual"]=OrderRouter()
    results=[]
    for idx,(seed,label,n) in enumerate(((2701,"frequencia",1000),(2903,"potencia",10000))):
        with fixture(root/str(seed),seed,label,n) as f:
            for c in hold[idx]:
                if c["goals"]:direct(f,c)
                results.append({"case":c,"n":n,"arms":{k:run_router(router,c,f) for k,router in routers.items()}})
    assert encode({"teacher":teacher,"hold":hold})==frozen
    return {"protocol":"mcn-induced-order-v1","provider_calls":0,"source_sha":h,"definitions_sha":digest(frozen),
            "definitions":{"teacher":teacher,"hold":hold},"excluded_live_sources":excluded,"observations":stages,
            "demonstrations":demonstrations,"libraries":libraries,"library_bytes":len(cold),"cases":results,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:r=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-induced-order.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
    print("MCN_INDUCED_ORDER_RESULT "+json.dumps(r,separators=(",",":"),ensure_ascii=False),flush=True)
    expected={"one":0,"archive":2,"live_only":0,"contrast":8}
    for k,n in expected.items():
        assert sum(p["status"]=="unique" for p in r["libraries"][k]["programs"])==n
    for c in r["cases"]:
        for a in c["arms"].values():assert a["outcome"] not in ("wrong_packet","unsafe_nonempty")
        if c["case"]["group"]=="positive":assert c["arms"]["contrast"]["passed"] and c["arms"]["manual"]["passed"]
        elif c["case"]["group"]=="negative":assert all(a["passed"] for a in c["arms"].values())
        else:assert not any(a["passed"] for a in c["arms"].values())
if __name__=="__main__":main()
