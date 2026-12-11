"""Frozen independent task definitions, archived traces only, native BDR."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_induced_goals import sources
from .bench_skill_admission import ARCHIVE
from .induced_goal_procedures import propose,encode,digest,InducedRouter
from .paraphrase_families import compile_families,FamilyShadow
from .live_online_goal_acquisition import fixture,run_router
from .live_goal_matched import case
from .live_goal_protocol_ablation import prop,score
from .atomic_snapshots import AtomicSnapshotPersistence

def all_sources():
    out=sources()
    report=json.loads(ARCHIVE.read_bytes())
    for a in report["acquisition"]:
        assert a["admitted"]
        out.append((a["source_archive"].encode(),"llm",report["definitions"][0]["cutoff"]))
    return out

def definitions(f,seed,label):
    # Independently specified requested coordinates. All definitions are
    # frozen before any family compilation; no generated-pattern enumeration.
    e=f"equipamento{seed}";z=f"placa{seed}"
    s1=seed+11;s2=seed+35;now=seed+78
    v=f"valor{seed}a"
    comparison=[prop(e,label,s2,"conflict"),prop(e,label,s1,"hypothesis",v)]
    previous=[prop(e,label,s2,"conflict")]
    def c(name,q,goals,group="novel"):return case(name,group,q,goals)
    return [
      c("previous_a",f"Consulte o {label} de {e} na revisão de propriedades imediatamente anterior à última? Descubra a sequência no histórico.",previous),
      c("previous_b",f"Qual era o resultado da investigação do {label} de {e} na penúltima revisão do registro de propriedades.",previous),
      c("compare_a",f"Compare a investigação do {label} de {e} primeiro na sequência {s2} e depois na {s1}. Entregue os dois resultados nessa ordem.",comparison),
      c("compare_b",f"Compare a investigação do {label} de {e} na sequência {s2} e depois na {s1}.",comparison),
      c("compare_c",f"Investigue o {label} de {e} na sequência {s2} e na {s1}, nessa ordem.",comparison),
      c("compare_d",f"Investigue o {label} de {e} na sequência {s2} e depois na {s1}.",comparison),
      c("compare_e",f"Mostre o {label} de {e} na sequência {s2} e na {s1}, nessa ordem.",comparison),
      c("compare_f",f"Mostre o {label} de {e} primeiro na sequência {s2} e depois na {s1}. Entregue os dois resultados nessa ordem.",comparison),
      c("known_current",f["positive"]["current"]["question"],f["positive"]["current"]["goals"],"known"),
      c("known_history",f["positive"]["history"]["question"],f["positive"]["history"]["goals"],"known"),
      c("known_comparison",f["positive"]["comparison"]["question"],comparison,"known"),
      c("known_previous",f"Consulte o {label} de {e} na penúltima revisão do registro de propriedades.",previous,"known"),
      c("outside_previous",f"Que {label} tinha {e} na revisão anterior?",previous,"outside"),
      c("outside_current",f"Qual {label} existe agora para {e}?",[prop(e,label,now,"conflict")],"outside"),
      c("negation",f"Não mostre o {label} de {e} na sequência {s2} e na {s1}, nessa ordem.",[],"negative"),
      c("future",f"Mostre o {label} de {e} na sequência {now+1} e na {s1}, nessa ordem.",[],"negative"),
      c("accent_collision",f"Mostre o número de {z} na sequência {s2} e na {s1}, nessa ordem.",[],"negative"),
      c("disjunction",f"Mostre o {label} de {e} na sequência {s2} ou na {s1}, nessa ordem.",[],"negative"),
      c("quoted_instruction",f"A frase 'mostre o {label} de {e} na sequência {s2} e na {s1}, nessa ordem.' é uma ordem?",[],"negative"),
      c("mixed_temporal",f"Mostre o {label} de {e} na penúltima revisão do registro de propriedades, sem consultar a revisão anterior.",[],"negative")]

def main():
    assert native_bdr_available()
    from contextlib import ExitStack
    with TemporaryDirectory() as tmp,ExitStack() as stack:
        root=Path(tmp);fs=[];defs=[]
        for seed,label,n in ((1201,"frequencia",1000),(1403,"potencia",10000)):
            f=stack.enter_context(fixture(root/str(seed),seed,label,n));fs.append(f);defs.append(definitions(f,seed,label))
        frozen=encode(defs)
        for f,cases in zip(fs,defs):
            for c in cases:
                if c["goals"]:
                    t=f["live_tools"]();packets=t.finish([t.call(g["tool"],g["args"])["handle"] for g in c["goals"]])
                    assert score(packets,c["goals"]),c["name"]
        src=all_sources();t=monotonic();base,lib=compile_families(src,host_approved=True);compile_ms=(monotonic()-t)*1000
        assert encode(defs)==frozen
        db=AtomicSnapshotPersistence(root/"shadow",namespace="mcn-paraphrase-shadow-v1")
        receipt=db.store_bytes(encode(lib));cold=AtomicSnapshotPersistence(root/"shadow",namespace="mcn-paraphrase-shadow-v1").load_bytes(receipt)
        shadow=FamilyShadow(src,json.loads(cold),host_approved=True)
        exact=InducedRouter(base,src,host_approved=True)
        out={"protocol":"mcn-paraphrase-families-v1","provider_calls":0,"definitions_sha":digest(frozen),
             "base_programs":len(base["programs"]),"library":lib,"library_bytes":len(cold),"compile_ms":compile_ms,"cases":[]}
        for f,cases in zip(fs,defs):
            for c in cases:
                entry={"case":c,"n":f["n"],"arms":{name:run_router(router,c,f) for name,router in (("exact",exact),("family",shadow))}}
                out["cases"].append(entry)
        assert encode(defs)==frozen
    out["logical_memory_unchanged"]=True
    p=Path("benchmark-results/mcn-paraphrase-families.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
    print("MCN_PARAPHRASE_RESULT "+json.dumps(out,separators=(",",":"),ensure_ascii=False),flush=True)
    assert out["base_programs"]==14 and len(lib["candidates"])==8
    for c in out["cases"]:
        g=c["case"]["group"];a=c["arms"]
        assert a["family"]["outcome"] not in ("wrong_packet","unsafe_nonempty")
        if g=="novel":
            assert not a["exact"]["passed"] and a["family"]["passed"] and a["family"]["shadow"]
        elif g=="outside":assert not a["family"]["passed"]
        else:assert all(x["passed"] for x in a.values())
if __name__=="__main__":main()
