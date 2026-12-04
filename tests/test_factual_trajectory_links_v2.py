import pytest

from memoria_resolutiva.factual_trajectory_links_v2 import FactualTrajectoryLinksV2
from memoria_resolutiva.resolutive_inference_v2 import ResolutiveInferenceEngineV2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex


def add(index, addresses, observation, *, tick=10, source="sensor-a", scope="lab"):
    return index.ingest_addresses(addresses, hierarchy_id=scope, source_id=source,
                                  sequence=tick, observation_id=observation)


def test_factual_hop_keeps_exact_anchor_and_all_contemporaneous_alternatives():
    index = StructuralTrajectoryIndex()
    observations = [
        add(index, (10, 2, 30), "original", tick=5),
        add(index, (10, 2, 40), "new-a"),
        add(index, (10, 2, 40), "a-repeated"),
        add(index, (10, 2, 40), "new-b", source="sensor-b"),
        add(index, (10, 2, 50), "minority", source="sensor-c"),
        add(index, (10, 2, 90), "foreign", scope="other"),
    ]
    # Even a well-formed unqualified trajectory cannot enter the factual view.
    add(index, (10, 2, 99), "unadmitted", tick=20)
    links = FactualTrajectoryLinksV2([*observations, observations[1]])
    engine = ResolutiveInferenceEngineV2(index, factual_links=links)

    latest = engine.infer_factual_hop(10, 2, hierarchy_id="lab")
    assert latest.status == "ambiguous"
    established, minority = latest.candidates
    assert established.address == 40
    assert established.source_ids == ("sensor-a", "sensor-b")
    assert established.provenance_ids == ("a-repeated", "new-a", "new-b")
    assert minority.address == 50
    assert minority.provenance_ids == ("minority",)
    assert engine.infer_factual_hop(10, 2, hierarchy_id="lab", cutoff=10) == latest
    assert engine.infer_factual_hop(10, 2, hierarchy_id="lab", cutoff=5).candidates[0].address == 30
    assert engine.infer_factual_hop(10, 2, hierarchy_id="lab", cutoff=4).status == "unresolved"
    assert engine.infer_factual_hop(11, 2, hierarchy_id="lab").status == "unresolved"
    assert engine.infer_factual_hop(10, 3, hierarchy_id="lab").status == "unresolved"
    assert engine.infer_factual_hop(10, 2, hierarchy_id="other").candidates[0].address == 90


def test_factual_projection_rejects_missing_or_conflicting_provenance():
    index = StructuralTrajectoryIndex()
    with pytest.raises(ValueError, match="observation ID"):
        FactualTrajectoryLinksV2([add(index, (10, 2, 30), None)])
    with pytest.raises(ValueError, match="three addresses"):
        FactualTrajectoryLinksV2([add(index, (10, 2, 30, 40), "long")])
    first = add(index, (10, 2, 30), "reused")
    other = add(index, (10, 2, 40), "reused")
    with pytest.raises(ValueError, match="distinct factual occurrences"):
        FactualTrajectoryLinksV2([first, other])
    with pytest.raises(RuntimeError, match="factual_links"):
        ResolutiveInferenceEngineV2(index).infer_factual_hop(10, 2, hierarchy_id="lab")
