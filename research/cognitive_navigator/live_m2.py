"""One bounded live experiment. Synthetic data only; no provider reasoning stored."""
import json
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_association_runtime import StructuralAssociationRuntime
from memoria_resolutiva.structural_text_recall import StructuralTextRecall
from memoria_resolutiva.persistent_structural_trajectory_v2 import PersistentStructuralTrajectoryRuntimeV2
from .m1 import TextNavigator, Dispatcher
from .agent import ModelReply, run_agent


class OpenAIModel:
    def __init__(self, api_key, model):
        self.key, self.model = api_key, model
        self.failure = None

    def complete(self, instructions, prompt):
        body=json.dumps({"model":self.model,"instructions":instructions,"input":prompt,
                         "store":False,"max_output_tokens":512,"reasoning":{"effort":"none"}}).encode()
        request=Request("https://api.openai.com/v1/responses",data=body,method="POST",
                        headers={"Authorization":"Bearer "+self.key,"Content-Type":"application/json"})
        try:
            with urlopen(request,timeout=20) as response:
                data=json.loads(response.read(2**20))
        except HTTPError as exc:
            self.failure={"http_status":exc.code}
            try:
                code=json.loads(exc.read(4096)).get("error",{}).get("code")
                if code in ("model_not_found","invalid_api_key","insufficient_quota","rate_limit_exceeded","unsupported_parameter","invalid_request_error","billing_hard_limit_reached"):
                    self.failure["code"]=code
            except Exception:
                pass
            raise RuntimeError("provider HTTP error") from None
        except (URLError,TimeoutError):
            self.failure={"category":"transport_error"}
            raise RuntimeError("provider transport error") from None
        parts=[p["text"] for item in data.get("output",[]) if item.get("type")=="message"
               for p in item.get("content",[]) if p.get("type")=="output_text"]
        usage=data.get("usage",{})
        return ModelReply("".join(parts),usage.get("input_tokens"),usage.get("output_tokens"))


def experiment(model, *, backend="sqlite"):
    animal="Nex"+secrets.token_hex(4)
    old="Cor"+secrets.token_hex(4)
    new="Cor"+secrets.token_hex(4)
    scope="mcn-live-synthetic"
    with TemporaryDirectory() as tmp:
        path=Path(tmp)
        opts={"backend":backend,"allow_fallback":False}
        raw=StructuralObservationStore(path/"raw",**opts)
        assoc=StructuralAssociationRuntime(raw,path/"assoc",**opts)
        recall=StructuralTextRecall(raw,assoc)
        texts=[f"Meu gato se chama {animal}",f"{animal} era da cor {old}",
               f"{animal} ficou da cor {new}","Meu cachorro se chama Veldor",
               "Veldor era da cor verde","Veldor ficou da cor cinza"]
        ids=[]
        for seq,text in enumerate(texts):
            ids.append(recall.observe(text,hierarchy_id=scope,source_id="synthetic",sequence=seq).observation_id)
        runtime=PersistentStructuralTrajectoryRuntimeV2(raw,path/"traj",**opts)
        before=runtime.snapshot_bytes()
        rows=raw.ordered_from(0)
        nav=TextNavigator(runtime.index,hierarchy_id=scope,observations=rows,max_seconds=120)
        dispatcher=Dispatcher(nav,max_calls=16,max_output_bytes=20000,max_seconds=120)
        question="Qual era a cor do meu gato antes de mudar? Responda apenas com o nome da cor."
        result=run_agent(model,dispatcher,question)
        citation_ids={c["observation_id"] for c in result["citations"]}
        evidence_correct={ids[0],ids[1],ids[2]} <= citation_ids
        # Exact answer and independently defined witness set. No LLM-as-judge.
        correct=result["status"]=="citation_checked" and result["answer"].strip().casefold()==old.casefold()
        unchanged=before==runtime.snapshot_bytes() and rows==raw.ordered_from(0)
        return {"status":result["status"],"correct":correct,"required_witnesses_present":evidence_correct,
                "logical_memory_unchanged":unchanged,"backend":backend,
                "metrics":result["metrics"],"expected_answer":old,"fixture":texts,
                "answer":result["answer"],"citations":result["citations"],
                "tool_audit":dispatcher.audit}


def main():
    key=os.environ.get("OPENAI_API_KEY")
    model=os.environ.get("MCN_MODEL","gpt-6.1-terra")
    report={"experiment":"MCN M2 live synthetic smoke","model":model}
    if not key:
        report.update(status="blocked_missing_provider_key",model_calls=0)
    else:
        provider=OpenAIModel(key,model)
        report.update(experiment(provider))
        if provider.failure:
            report['provider_failure']=provider.failure
    target=Path("benchmark-results/mcn-m2-live.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n","utf-8")
    print(json.dumps(report,ensure_ascii=False))
    # Report negative outcomes without presenting successful workflow as successful experiment.
    if report.get("logical_memory_unchanged") is False:
        raise SystemExit("memory mutation gate failed")


if __name__=="__main__":
    main()
