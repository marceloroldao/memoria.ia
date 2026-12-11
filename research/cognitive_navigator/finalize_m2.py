"""Three-case finalization regression with independent synthetic holdout."""
import json
import os
from pathlib import Path
import random
import secrets
from .guided_m2 import holdout, REGRESSION_SEED
from .pilot_m2 import cases, run_case, full_history
from .live_m2 import OpenAIModel

PRIOR_HOLDOUT_SEED=11786771142990566923

def new_case(seed):
    rng=random.Random(seed)
    a,b,c,d=["Nex"+format(rng.getrandbits(48),"012x") for _ in range(4)]
    x,y=["Val"+format(rng.getrandbits(48),"012x") for _ in range(2)]
    return {"name":"new_indirect","facts":[f"A bancada {c} usa o fusível {y}.",f"A fonte {a} está ligada à bancada {b}.",f"A bancada {b} usa o fusível {x}.",f"Minha fonte tem identificação {a}.",f"Meu osciloscópio tem identificação {d}."],
            "question":"Qual é o identificador do fusível da bancada à qual minha fonte está ligada? Responda somente o identificador.",
            "status":"answered","expected":x,"required":[1,2,3]}

def main():
    key=os.getenv("OPENAI_API_KEY")
    name=os.getenv("MCN_MODEL","gpt-6.1-terra")
    seed=secrets.randbits(64)
    report={"protocol":"mcn-m2-finalization-v1","model":name,"regression_seed":str(REGRESSION_SEED),"prior_holdout_seed":str(PRIOR_HOLDOUT_SEED),"new_seed":str(seed),"max_provider_calls":24,"cases":[],"status":"completed","backend":"sqlite"}
    if not key:
        report["status"]="blocked_missing_provider_key"
    else:
        model=OpenAIModel(key,name)
        for case in [cases(REGRESSION_SEED)[0],holdout(PRIOR_HOLDOUT_SEED),new_case(seed)]:
            item=run_case(case,model,guided=True,reserve_final=True)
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
    target=Path("benchmark-results/mcn-m2-finalize.json")
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n","utf-8")
    print("MCN_FINALIZE_RESULT "+json.dumps(report,ensure_ascii=False,separators=(",",":")))
    if any(not c["logical_memory_unchanged"] for c in report["cases"]):
        raise SystemExit("memory mutation gate failed")

if __name__=="__main__":
    main()
