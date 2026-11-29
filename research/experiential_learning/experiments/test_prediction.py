import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

from research.experiential_learning.experiments.benchmark import BLOCK, benchmark_seed
from research.experiential_learning.experiments.journal import ObservationJournal
from research.experiential_learning.experiments.prediction import Observation, TrajectoryCompetition

LIBRARY = os.getenv("BDR_ATOMIC_LIBRARY")


def symbols(seed):
    return random.Random(seed).sample(range(1 << 48), 4)


@pytest.mark.parametrize("seed", range(8))
def test_abstention_competition_and_read_only_inference(seed):
    a, b, c, d = symbols(seed)
    model = TrajectoryCompetition(half_life=None)
    prefix = (a, a, b)
    assert model.predict(prefix).reason == "unseen-prefix"
    model.admit(Observation(0, prefix, c, "episode:0"))
    model.admit(Observation(1, prefix, c, "episode:0"))
    assert model.predict(prefix).reason == "insufficient-independent-support"
    model.admit(Observation(2, prefix, d, "episode:2"))
    assert model.predict(prefix).address is None
    model.admit(Observation(3, prefix, c, "episode:3"))
    prediction = model.predict(prefix)
    assert prediction.address == c
    assert {candidate.address for candidate in prediction.candidates} == {c, d}
    assert prediction.compare(d) == "competing-continuation"
    assert prediction.compare(a) == "unseen-continuation"
    assert prediction.compare(c) == "correct"
    assert model.predict((a, b)).address is None
    assert model.predict((b,)).address is None
    assert model.predict(prefix) == prediction
    assert model.cursor == 4


def test_one_lineage_contradiction_preserves_both_outcomes_with_capped_mass():
    model = TrajectoryCompetition(half_life=None)
    prefix = (1, 2)
    for step, outcome in enumerate((3, 4, 3, 3)):
        model.admit(Observation(step, prefix, outcome, "same-origin"))
    prediction = model.predict(prefix)
    assert prediction.address is None
    assert [candidate.mass for candidate in prediction.candidates] == [0.5, 0.5]


@pytest.mark.skipif(not LIBRARY, reason="the pinned native BDR is required")
def test_durable_idempotency_and_replay_in_fresh_process(tmp_path):
    library = Path(LIBRARY)
    records = [Observation(step, (1, 1, 2), 3, f"source:{step}") for step in range(3)]
    with ObservationJournal(tmp_path, library) as store:
        for record in records:
            assert store.append(record)
        assert not store.append(records[0])
        with pytest.raises(ValueError, match="conflicting replay"):
            store.append(Observation(0, (1, 1, 2), 4, "source:0"))
        with pytest.raises(ValueError, match="next admission"):
            store.append(Observation(4, (1, 1, 2), 4, "source:4"))
        assert store.count == 3
    output = subprocess.check_output([
        sys.executable, "-c", """
from pathlib import Path
import sys
from research.experiential_learning.experiments.journal import ObservationJournal
from research.experiential_learning.experiments.prediction import TrajectoryCompetition
model = TrajectoryCompetition()
with ObservationJournal(Path(sys.argv[1]), Path(sys.argv[2])) as journal:
    for record in journal.observations():
        model.admit(record)
    assert model.cursor == journal.count
    print(model.cursor, model.predict((1, 1, 2)).address)
""", str(tmp_path), str(library)], text=True)
    assert output.strip() == "3 3"


@pytest.mark.skipif(not LIBRARY, reason="the pinned native BDR is required")
def test_prediction_is_recorded_before_observation_and_regimes_recover(tmp_path):
    trace = io.StringIO()
    rows, _, retained, growth = benchmark_seed(
        17, "return_100", tmp_path, Path(LIBRARY), trace,
    )
    events = [json.loads(line) for line in trace.getvalue().splitlines()]
    assert retained and len(events) == 2 * len(rows)
    assert set(growth) == {32, 64, 96}
    for step, (prediction, observation) in enumerate(zip(events[::2], events[1::2])):
        assert prediction["event"] == "prediction"
        assert observation["event"] == "observation"
        assert prediction["step"] == observation["observation"]["step"] == step
    assert rows[0][0]["adaptive"] is None
    # The first changed observation does not overwrite accumulated support.
    assert rows[BLOCK + 1][0]["adaptive"] != rows[BLOCK + 1][1]
    for i in (BLOCK, 2 * BLOCK, 3 * BLOCK):
        assert all(predictions["adaptive"] == observed
                   for predictions, observed, _, _ in rows[i - 4:i])
    assert len(events[-2]["evidence"]["candidates"]) == 2
