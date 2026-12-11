import pytest
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.structural_text_recall import structural_text_symbol
from memoria_resolutiva.textual import tokenize
from research.cognitive_navigator.evidence_path import RefinedNavigator,PathDispatcher,EvidenceContract

def make():
    idx=StructuralTrajectoryIndex()
    texts=["Minha antena tem identificação Alpha.","A antena Alpha está conectada ao controlador Beta.","O código do controlador Beta é Gamma.","O código do controlador Delta é Eta."]
    for i,t in enumerate(texts+["Minha antena tem identificação Secret."]):
        idx.ingest_addresses([structural_text_symbol(w) for w in tokenize(t)],hierarchy_id="scope" if i<4 else "foreign",source_id="fixture",sequence=i,observation_id=str(i))
    return RefinedNavigator(idx,hierarchy_id="scope"),texts

def test_refinement_conjunction_and_scope():
    nav,texts=make();gate=PathDispatcher(nav)
    result=gate.call("refine_text",{"fragment":"minha antena"})
    assert result["status"]=="ok" and len(result["data"]["matches"])==1
    assert len(gate.call("refine_text",{"fragment":"código controlador Beta"})["data"]["matches"])==1
    assert gate.call("refine_text",{"fragment":"antena Secret"})["data"]["status"]=="unresolved"
    assert gate.call("refine_text",{"fragment":"minha","hierarchy_id":"foreign"})["status"]=="rejected"

def test_path_gate_rejects_missing_link_wrong_terminal_and_cross_chain():
    nav,texts=make()
    c=EvidenceContract(nav,"Qual código do controlador da minha antena?",["minha antena","antena controlador","código controlador"])
    delivered=dict(zip(map(str,range(4)),texts))
    citations=[{"observation_id":str(i),"quote":texts[i]} for i in range(4)]
    assert c.verify("Gamma",citations[:3],delivered)["passed"]
    assert c.verify("Beta",citations[:2],delivered)["reason"]=="missing_or_extra_stage"
    assert c.verify("Eta",[citations[0],citations[1],citations[3]],delivered)["reason"]=="missing_rare_bridge"
    assert c.verify("Fabricado",citations[:3],delivered)["reason"]=="terminal_answer_not_witnessed"
    # Structural gate cannot distinguish the semantic role of Beta from Gamma.
    assert c.verify("Beta",citations[:3],delivered)["passed"]

def test_refinement_limit_not_truncation():
    nav,_=make()
    nav._max_rows=1
    assert nav.refine_text("controlador")["status"]=="bounded"
    assert nav.refine_text("código controlador Beta")["status"]=="candidates"
