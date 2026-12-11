import json
from research.cognitive_navigator.scale_m2 import fixture,bm25_rank,control,ingest,SCOPE
from research.cognitive_navigator.agent import ModelReply
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_text_recall import StructuralTextRecall
from memoria_resolutiva.structural_association_runtime import StructuralAssociationRuntime

def test_nested_corpus_and_oracle():
    a,b=fixture(8,100),fixture(8,1000)
    assert len(a["facts"])==100 and len(b["facts"])==1000
    assert set(a["facts"])<=set(b["facts"])
    assert a["expected"]==b["expected"] and a["expected"] not in a["question"]
    assert len(bm25_rank(a["facts"],a["question"]))==12

def test_batch_raw_adapter_matches_canonical(tmp_path):
    raw=StructuralObservationStore(tmp_path/"direct",backend="sqlite",allow_fallback=False)
    standard=StructuralObservationStore(tmp_path/"standard",backend="sqlite",allow_fallback=False)
    assoc=StructuralAssociationRuntime(standard,tmp_path/"assoc",backend="sqlite",allow_fallback=False)
    recall=StructuralTextRecall(standard,assoc)
    text="Registro Nex01: Val12."
    oid=ingest(raw,text,0)
    expected=recall.observe(text,hierarchy_id=SCOPE,source_id="scale-fixture",sequence=0,source_kind="synthetic").observation_id
    assert oid==expected and raw.get(oid)==standard.get(expected)

class NoModel:
    def complete(self,*args): raise AssertionError("must not call provider")

def test_full_history_budget_prevents_call():
    c=fixture(9,1000)
    ids=["observation:"+str(i) for i in range(1000)]
    result=control(c,ids,list(range(1000)),NoModel())
    assert result["status"]=="context_cap_exceeded" and result["model_calls"]==0

class Fake:
    def complete(self,*args):
        return ModelReply(json.dumps({"status":"unresolved","answer":"","citations":[]}),10,10)

def test_control_scores_original_required_ids():
    c=fixture(9,100)
    ids=[str(i) for i in range(100)]
    chosen=[c["required"][0]]
    out=control(c,ids,chosen,Fake())
    assert out["required_retrieved"]==1 and not out["score"]["passed"]
