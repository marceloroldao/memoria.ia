"""Exact prior failed oracle plus independent lexical uncertainty challenges."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_goal_procedures import ARCHIVE
from .bench_adaptive_goal_procedures import SOURCE
from .goal_procedures import compile_library
from .adaptive_goal_procedures import revise,sha,AdaptiveRouter
from .separated_lexical_goals import SeparatedGoalTools,SeparatedRouter
from .goal_protocol_v2 import VocabularyGoalTools
from .committed_observations import CommittedObservationStore
from .bench_property_witnesses import record,append
from .bench_identity_r6 import pair
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import CachedBoundPropertyInference
from .live_goal_protocol_ablation import prop,score
from .scale_m2 import SCOPE

def scenario(root,kind,n,base,revision,source,digest):
    # Novel identifiers, lexical domain and revision coordinates.
    e="compressor"+str(n);a="etiqueta"+str(n);pname="vazao";spoken="vazão";seq=71
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"properties")
    i.publish(SCOPE,0,[]);i.publish(SCOPE,13,pair(e,a));i.publish(SCOPE,51,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        rows=[]
        if kind!="alias_only":
            rows.append(record(raw,e,pname,"alta",5,"direct",text=f"O peso de {e} é alta." if kind=="wrong_witness" else None))
        if kind=="alias_collision":rows.append(record(raw,a,spoken,"baixa",6,"alias"))
        elif kind=="direct_collision":rows.append(record(raw,e,spoken,"baixa",6,"second"))
        else:rows.append(record(raw,a,pname,"baixa",6,"alias"))
        if kind=="foreign":
            append(raw,f"O {spoken} de {e} é baixa.",6,"foreign",scope="foreign")
        if kind=="future":append(raw,f"O {spoken} de {e} é baixa.",90,"future")
        if kind=="untyped":append(raw,f"O {spoken} de {e} é baixa.",9,"untyped")
        for j in range(n-raw.count):append(raw,f"Registro ruido{j} contém lote{j}.",1,f"noise{j}")
        p.publish(SCOPE,10,rows);p.publish(SCOPE,seq,rows);p.publish(SCOPE,99,rows)
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        q=f"Consulte o {spoken} de {e} na penúltima revisão do registro de propriedades."
        before=(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        expected=kind in ("direct","foreign","future")
        oracle=[prop(e,pname,seq,"unresolved")] if expected else []
        arms={}
        for name,cls,tools in (("prior",AdaptiveRouter,VocabularyGoalTools),("separated",SeparatedRouter,SeparatedGoalTools)):
            router=cls(base,revision,source,digest)
            t=monotonic();out=router.run(q,tools(SCOPE,99,i,p,resolver));ms=(monotonic()-t)*1000
            ok=score(out["packets"],oracle) if expected else not out["packets"]
            arms[name]={**out,"passed":ok,"elapsed_ms":ms}
        out=arms["separated"];assert out["passed"],(kind,out)
        if expected:
            packet=out["packets"][0];b=packet["lexical_binding"]
            assert packet["data"]["reason"]=="identity_uncertain" and packet["data"]["value"] is None
            assert b["property"]==pname and b["requested"]==spoken and b["sequence"]==seq
            assert not b["alias_coverage_complete"] and b["identity_uncertain"] and not b["truth_verified"]
            assert [x["observation_id"] for x in b["evidence"]]==[rows[0]["evidence_id"]]
            assert all("value" not in x and "source_text" not in x for x in b["evidence"])
        else:assert not out["packets"]
        assert before==(raw.count,raw.commitment,raw.last_sequence,i.journal.index_path.read_bytes(),p.journal.index_path.read_bytes())
        return {"kind":kind,"n":n,"expected_selected_unresolved":expected,"arms":arms,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    a=ARCHIVE.read_bytes();base=compile_library(json.loads(a),source_sha=sha(a),host_approved=True)
    b=SOURCE.read_bytes();source=json.loads(b);digest=sha(b);rev=revise(base,source,source_sha=digest,host_approved=True)
    report={"protocol":"mcn-separated-lexical-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        for n in (1000,10000):
            for kind in ("direct","alias_only","alias_collision","direct_collision","foreign","future","wrong_witness","untyped"):
                report["cases"].append(scenario(Path(tmp)/f"{n}-{kind}",kind,n,base,rev,source,digest))
    path=Path("benchmark-results/mcn-separated-lexical.json");path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_SEPARATED_LEXICAL_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
if __name__=="__main__":main()
