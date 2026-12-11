"""Matched typed evidence snapshots, actual R6/R7/R8, no LLM."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .scale_m2 import SCOPE
from .bench_identity_r6 import pair
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry,PropertyInference

def row(e,p,v,k,*,scope=SCOPE,lineage=None):
    return {"hierarchy":scope,"entity":e,"property":p,"value":v,
            "lineage":lineage or "source-"+k,"evidence_id":k}

def main():
    assert native_bdr_available()
    report={"protocol":"mcn-typed-r8-v1","provider_calls":0,"cases":[]}
    with TemporaryDirectory() as tmp:
        root=Path(tmp);identity=TemporalIdentityRegistry(root/"identity");props=PropertyRegistry(root/"properties")
        # Host-controlled admission sequence shared by both journals. No
        # semantic parser or inferred property equivalence is involved.
        identity.publish(SCOPE,10,[])
        linked=pair("alpha","beta")
        identity.publish(SCOPE,20,linked)
        identity.publish(SCOPE,40,linked+[{**linked[0],"terminal":"different","lineage":"new","evidence_id":"new"}])
        identity.publish(SCOPE,50,[])
        identity.publish(SCOPE,60,linked)
        identity.publish("foreign",999,pair("alpha","foreignalias",hierarchy="foreign"))
        a=row("alpha","codigo","azul","a");b=row("alpha","codigo","azul","b")
        alt=row("beta","codigo","verde","c");weight=row("alpha","peso","leve","d")
        unrelated=row("other","codigo","preto","e")
        same=row("alpha","codigo","verde","f",lineage=a["lineage"])
        props.publish(SCOPE,10,[a,b,weight,unrelated])
        props.publish(SCOPE,20,[a,b,weight,unrelated,row("beta","codigo","azul","g")])
        props.publish(SCOPE,30,[a,b,alt,weight,unrelated])
        props.publish(SCOPE,40,[a,b,weight,unrelated])
        props.publish(SCOPE,60,[row("beta","codigo","verde","h"),weight,unrelated])
        props.publish(SCOPE,70,[a,same,weight,unrelated])
        props.publish(SCOPE,80,[weight,unrelated])
        props.publish("foreign",999,[row("alpha","codigo","vermelho","foreign",scope="foreign")])
        identity=TemporalIdentityRegistry(root/"identity");props=PropertyRegistry(root/"properties")
        assert props.journal.backend==identity.journal.backend=="bdr"
        before=(identity.journal.index_path.read_bytes(),props.journal.index_path.read_bytes())
        query=PropertyInference(identity,props)
        checks=[
          ("before_first","alpha","codigo",9,"unresolved",None,"revision_unavailable"),
          ("initial_direct","alpha","codigo",10,"hypothesis","azul","typed_r8_supported_not_truth"),
          ("unrelated_property","alpha","peso",10,"hypothesis","leve","typed_r8_supported_not_truth"),
          ("agreed_alias","alpha","codigo",20,"hypothesis","azul","typed_r8_supported_not_truth"),
          ("minority_conflict","alpha","codigo",30,"conflict",None,"competing_admitted_values"),
          ("identity_contested","alpha","codigo",40,"unresolved",None,"identity_uncertain"),
          ("identity_withdrawn","alpha","codigo",50,"unresolved",None,"identity_uncertain"),
          ("alias_only_readmitted","alpha","codigo",60,"hypothesis","verde","typed_r8_supported_not_truth"),
          ("same_lineage_conflict","alpha","codigo",70,"conflict",None,"competing_admitted_values"),
          ("missing_property","alpha","codigo",80,"unresolved",None,"no_property_evidence"),
          ("historic_replay","alpha","codigo",20,"hypothesis","azul","typed_r8_supported_not_truth"),
          ("unknown_entity","unknown","codigo",60,"unresolved",None,"no_property_evidence"),
          ("other_entity","other","codigo",60,"hypothesis","preto","typed_r8_supported_not_truth"),
          ("unknown_property","alpha","altura",60,"unresolved",None,"no_property_evidence")]
        for name,e,p,s,status,v,reason in checks:
            t=monotonic();out=query.query(SCOPE,e,p,s);ms=(monotonic()-t)*1000
            passed=(out["status"],out["value"],out["reason"])==(status,v,reason)
            report["cases"].append({"kind":name,"result":out,"passed":passed,"elapsed_ms":ms})
        by={x["kind"]:x["result"] for x in report["cases"]}
        assert by["minority_conflict"]["r8"]["status"]=="resolved" and by["minority_conflict"]["r8"]["value"]=="azul"
        assert by["minority_conflict"]["eligible_evidence_ids"]==["a","b","c"]
        assert by["initial_direct"]["r8"]["provenance_ids"]==["a","b"]
        assert by["alias_only_readmitted"]["r8"]["provenance_ids"]==["h"]
        assert by["historic_replay"]==by["agreed_alias"]
        assert by["identity_withdrawn"]["identity"]["retired_indications"]
        assert before==(identity.journal.index_path.read_bytes(),props.journal.index_path.read_bytes())
        report["logical_memory_unchanged"]=True
    p=Path("benchmark-results/mcn-property-r8.json");p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("MCN_PROPERTY_R8_RESULT "+json.dumps(report,separators=(",",":"),ensure_ascii=False),flush=True)
    assert all(c["passed"] for c in report["cases"])
if __name__=="__main__":main()
