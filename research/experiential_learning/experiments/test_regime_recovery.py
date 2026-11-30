import io
import json
import os
from collections import defaultdict
from pathlib import Path

import pytest

from research.experiential_learning.experiments.regime_recovery import (
    DEVELOPMENT_SEEDS, HORIZON, MODELS, PREFIX_COUNT, RESERVED_SEEDS, metrics,
    run_pair, schedule,
)


def test_schedule_pairs_opaque_contexts_and_reserves_seeds():
    assert set(DEVELOPMENT_SEEDS).isdisjoint(RESERVED_SEEDS)
    returning = list(schedule(2000, 0, True))
    novel = list(schedule(2000, 0, False))
    assert returning == list(schedule(2000, 0, True))
    assert [(q.prefix, q.phase, q.offset) for q in novel] == [
        (q.prefix, q.phase, q.offset) for q in returning
    ]
    assert len({q.prefix for q in returning[:PREFIX_COUNT]}) == PREFIX_COUNT
    phases = defaultdict(list)
    for before, after in zip(returning, novel, strict=True):
        assert before.target == before.outcome
        assert (before == after) == (before.phase < 2)
        phases[before.prefix, before.phase].append(before.offset)
    assert len(phases) == 3 * PREFIX_COUNT
    assert len({len(offsets) for offsets in phases.values()}) > 1
    for offsets in phases.values():
        assert HORIZON <= len(offsets) <= 24
        assert offsets == list(range(len(offsets)))


def test_native_pair_reopens_and_abstains_before_seeing_reset_outcome(tmp_path):
    library = os.getenv("BDR_ATOMIC_LIBRARY")
    if library is None:
        pytest.skip("set BDR_ATOMIC_LIBRARY to run the native contract")
    trace = io.StringIO()
    rows = run_pair(2000, 0, True, tmp_path, Path(library), trace)
    assert len(rows) == 3 * PREFIX_COUNT
    for (_, phase), episode in rows.items():
        assert episode[0][0]["reset"] is None
        assert episode[1][0]["reset"] is None
        assert episode[2][0]["reset"] == episode[2][2]
        if phase > 0:
            assert episode[0][0]["last"] != episode[0][2]
    events = [json.loads(line) for line in trace.getvalue().splitlines()]
    for prediction, observation in zip(events[::2], events[1::2], strict=True):
        assert prediction["event"] == "prediction"
        assert observation["event"] == "observation"
        assert prediction["step"] == observation["step"]
        assert "outcome" not in prediction
        assert set(prediction["predictions"]) == set(MODELS)


def test_metrics_preserve_wrong_answers_abstentions_and_censoring():
    episode = [({"history": None}, 1, 1), ({"history": 9}, 1, 1)] + [
        ({"history": 1}, 2, 1)
    ] * (HORIZON - 2)
    missed = [({"history": None}, 1, 1)] * HORIZON
    result = metrics([episode, missed], "history")
    assert result == {
        "correct": 0, "errors": HORIZON - 1, "abstained": HORIZON + 1,
        "recovery_offsets": [2, None],
    }
