"""Predeclared mixed-domain routing experiment, no provider calls."""
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .atomic_snapshots import AtomicSnapshotPersistence,AtomicTrajectoryRuntime
from .compact_observations import CompactObservationStore
from .scale_m2 import fixture,ingest,SCOPE
from .bench_procedure_family import variant
from .evidence_path import RefinedNavigator,EvidenceContract
from .procedural_memory import compile_validated
from .procedure_family import merge
from .skill_library import build_library,save_library,load_library,encode_library,SkillRouter,skill_id
from .pilot_m2 import score

ARCHIVE=Path(__file__).parent/"results"/"M2_PROCEDURE_FAMILY_48722837993.json"
DOMAINS={
    "bike":{"question":"Qual é o código do depósito onde está guardada minha bicicleta?",
            "stages":["minha bicicleta","bicicleta depósito","código depósito"],
            "patterns":["Minha bicicleta se chama {a}.","A bicicleta {a} está guardada no depósito {b}.","O código do depósito {b} é {v}."],
            "alias":"Qual o código do depósito da minha bicicleta?"},
    "scope":{"question":"Qual é a senha do laboratório onde está instalado meu microscópio?",
             "stages":["meu microscópio","microscópio laboratório","senha laboratório"],
             "patterns":["Meu microscópio possui etiqueta {a}.","O microscópio {a} está instalado no laboratório {b}.","A senha do laboratório {b} é {v}."],
             "alias":"Qual a senha do laboratório do meu microscópio?"},
    "color":{"question":"Qual é a cor do meu gato?",
             "stages":["meu gato","cor gato"],"patterns":["Meu gato se chama {a}.","A cor do gato {a} é {v}."],
             "alias":"Qual a cor do meu gato?"}
}
ANTENNA_ALIAS="Qual o código do controlador da minha antena?"
AMBIGUOUS="Qual é a informação do meu equipamento?"

def corpus(domain,seed):
    spec=DOMAINS[domain];rng=random.Random(seed)
    a,b,v=["Id"+format(rng.getrandbits(48),"012x") for _ in range(3)]
    facts=[p.format(a=a,b=b,v=v) for p in spec["patterns"]]
    return {"name":domain,"question":spec["question"],"facts":facts,"required":list(range(len(facts))),
            "expected":v,"status":"answered"},[a,b][:len(facts)-1]

def train(root,domain,seed):
    c,bridges=corpus(domain,seed)
    with CompactObservationStore(root/"raw",compress=True) as raw:
        ids=[ingest(raw,t,i) for i,t in enumerate(c["facts"])]
        rt=AtomicTrajectoryRuntime(raw,root/"traj")
        nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=raw.ordered_from(0))
        tids={t.observation_id:t.trajectory_id for t in rt.index.snapshot()}
        citations=[]
        for oid in ids:
            w=nav.witnesses(tids[oid]);assert w["status"]=="observed"
            citations.append({"observation_id":oid,"quote":w["source_text"]})
        stages=DOMAINS[domain]["stages"]
        check=EvidenceContract(nav,c["question"],stages).verify(c["expected"],citations,{x["observation_id"]:x["quote"] for x in citations})
        assert check["passed"] and all(b.casefold() in bs for b,bs in zip(bridges,check["bridges"]))
        check={**check,"bridges":[[b.casefold()] for b in bridges]}
        result={"status":"citation_checked","answer":c["expected"],"citations":citations,"metrics":{"evidence_path":check}}
        assert score(c,ids,result,set())["passed"]
        return merge([compile_validated(c["question"],stages,result,oracle_passed=True)])

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-skill-library-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        antenna=json.loads(ARCHIVE.read_text())["families"][-1]["program"]
        entries=[(antenna,[ANTENNA_ALIAS,AMBIGUOUS],"validated antenna family run 48722837993")]
        for i,domain in enumerate(DOMAINS):
            f=train(root/("train"+domain),domain,8100+i)
            aliases=[DOMAINS[domain]["alias"]]+([AMBIGUOUS] if domain=="bike" else [])
            entries.append((f,aliases,"supervised synthetic training "+domain))
        library=build_library(entries)
        assert encode_library(library)==encode_library(build_library(list(reversed(entries))+entries[:1]))
        p=AtomicSnapshotPersistence(root/"library",namespace="mcn-skill-library-v1")
        receipt=save_library(p,library)
        restored=load_library(AtomicSnapshotPersistence(root/"library",namespace="mcn-skill-library-v1"),receipt)
        assert encode_library(library)==encode_library(restored)
        router=SkillRouter(restored)
        report.update(library_bytes=len(encode_library(restored)),skill_count=len(restored["skills"]),receipt=receipt.as_dict())
        # One shared mixed corpus; all domains coexist. Novel IDs and shuffled order.
        ant=variant(89123,10000,(1,1,1))
        cases=[ant]+[corpus(domain,89200+i)[0] for i,domain in enumerate(DOMAINS)]
        texts=list(ant["facts"])
        for c in cases[1:]:
            c["required"]=[len(texts)+i for i in c["required"]]
            texts.extend(c["facts"])
        order=list(range(len(texts)));random.Random(89300).shuffle(order)
        positions={old:new for new,old in enumerate(order)}
        texts=[texts[i] for i in order]
        for c in cases:c["required"]=[positions[i] for i in c["required"]]
        with CompactObservationStore(root/"eval"/"raw",compress=True) as raw:
            ids=[ingest(raw,t,i) for i,t in enumerate(texts)]
            rt=AtomicTrajectoryRuntime(raw,root/"eval"/"traj")
            rows=raw.ordered_from(0);before=rt.snapshot_bytes();seq=raw.last_sequence
            report["observations"]=len(texts)
            def execute(q):
                nav=RefinedNavigator(rt.index,hierarchy_id=SCOPE,observations=rows,max_calls=256,max_seconds=120)
                t=monotonic();out=router.run(q,nav);ms=(monotonic()-t)*1000
                return out,ms,len(nav.audit)
            for c,entry in zip(cases,entries):
                for label,q in (("canonical",c["question"]),("alias",entry[1][0]),("case_punctuation",c["question"].upper().rstrip("?")+"!")):
                    out,ms,audit=execute(q)
                    passed=score(c,ids,out,set())["passed"] and out["route"]["skill_id"]==skill_id(entry[0])
                    report["cases"].append({"kind":label,"domain":c["name"],"question":q,"result":out,"passed":passed,"elapsed_ms":ms,"navigator_calls":audit})
            for label,q,reason in (
                ("unknown","Qual é o preço da minha antena?","unknown_skill"),
                ("unapproved_paraphrase","Diga a cor que tem meu gato.","unknown_skill"),
                ("ambiguous",AMBIGUOUS,"ambiguous_skill"),
                ("negated_question","Qual não é a cor do meu gato?","unknown_skill")):
                out,ms,audit=execute(q)
                report["cases"].append({"kind":label,"question":q,"result":out,"passed":out["status"]=="unresolved" and out["reason"]==reason and audit==0,"elapsed_ms":ms,"navigator_calls":audit})
            report["logical_memory_unchanged"]=before==rt.snapshot_bytes() and rows==raw.ordered_from(0) and seq==raw.last_sequence
    path=Path("benchmark-results/mcn-skill-library.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_SKILL_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert report["logical_memory_unchanged"] and all(c["passed"] for c in report["cases"])

if __name__=="__main__":main()
