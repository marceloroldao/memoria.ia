"""Bounded guided-controller regression and independent synthetic holdout."""
import json
import os
import secrets
from pathlib import Path
import random
from .pilot_m2 import cases, run_case, full_history
from .live_m2 import OpenAIModel

REGRESSION_SEED=5165214194238028408

def holdout(seed):
    rng=random.Random(seed)
    a,b,c,d=["Nex"+format(rng.getrandbits(48),"012x") for _ in range(4)]
    x,y=["Val"+format(rng.getrandbits(48),"012x") for _ in range(2)]
    return {"name":"holdout_indirect","facts":[f"O laboratório {b} usa a senha {x}.",f"Meu microscópio é identificado como {a}.",f"O laboratório {c} usa a senha {y}.",f"O equipamento {a} fica no laboratório {b}.",f"Meu telescópio é identificado como {d}."],
            "question":"Qual é a senha do laboratório onde fica meu microscópio? Responda somente a senha.",
            "status":"answered","expected":x,"required":[0,1,3]}

def main():
    key=os.environ.get("OPENAI_API_KEY")
    model_name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    seed=secrets.randbits(64)
    report={"protocol":"mcn-m2-guided-v1","model":model_name,"regression_seed":str(REGRESSION_SEED),"holdout_seed":str(seed),"max_provider_calls":14,"cases":[],"status":"completed","backend":"sqlite"}
    if not key:
        report["status"]="blocked_missing_provider_key"
    else:
        model=OpenAIModel(key,model_name)
        for case in [cases(REGRESSION_SEED)[0],holdout(seed)]:
            item=run_case(case,model,guided=True)
            report["cases"].append(item)
            if item["result"]["status"] in ("provider_error","usage_unavailable"):
                report["status"]="stopped_provider_or_usage"
                break
            item["full_history_control"]=full_history(case,item["observation_ids"],model)
            if item["full_history_control"].get("status")=="provider_error" or not item["full_history_control"].get("metrics",{}).get("usage_complete"):
                report["status"]="stopped_provider_or_usage"
                break
        if model.failure:
            report["provider_failure"]=model.failure
    target=Path("benchmark-results/mcn-m2-guided.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("MCN_GUIDED_RESULT "+json.dumps(report,ensure_ascii=False,separators=(",",":")))
    if any(not c["logical_memory_unchanged"] for c in report["cases"]):
        raise SystemExit("memory mutation gate failed")

if __name__=="__main__":
    main()
