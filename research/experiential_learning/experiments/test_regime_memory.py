import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from research.experiential_learning.experiments.journal import ObservationJournal
from research.experiential_learning.experiments.prediction import Observation
from research.experiential_learning.experiments.regime_memory import RegimeMemory
from research.experiential_learning.experiments.regime_recovery import project_history


def test_recall_uses_two_new_witnesses_for_an_established_mode():
    model = RegimeMemory(window=6)
    for outcome in (11,) * 6 + (22,) * 6:
        model.admit(outcome)
    for outcome in (11, 99, 11):
        model.admit(outcome)
        assert model.predict(recall=True) == model.predict(recall=False) == 22
    model.admit(11)
    for _ in range(3):
        assert model.predict(recall=True) == 11
        assert model.predict(recall=False) == 22


def test_unfamiliar_mode_still_requires_confirmation():
    model = RegimeMemory(window=6)
    for outcome in (11,) * 6 + (22,) * 6 + (33,) * 2:
        model.admit(outcome)
    assert model.predict(recall=True) == model.predict(recall=False) == 22
    model.admit(33)
    assert model.predict(recall=True) == model.predict(recall=False) == 22
    model.admit(33)
    assert model.predict(recall=True) == model.predict(recall=False) == 33


def test_recall_replays_interleaved_prefixes_in_fresh_process(tmp_path):
    library = os.getenv("BDR_ATOMIC_LIBRARY")
    if not library:
        pytest.skip("set BDR_ATOMIC_LIBRARY to run the native contract")
    observations = []
    with ObservationJournal(tmp_path, Path(library)) as journal:
        for outcome in (11,) * 6 + (22,) * 6 + (11,) * 2:
            for prefix, address in (((1, 1), outcome), ((2,), 99)):
                step = len(observations)
                item = Observation(step, prefix, address, f"observed:{step}")
                assert journal.append(item)
                observations.append(item)
    expected = project_history(observations)
    assert expected[(1, 1)]["recall"] == 11
    assert expected[(1, 1)]["local_only"] == 22
    assert expected[(2,)]["recall"] == expected[(2,)]["local_only"] == 99
    output = subprocess.check_output([
        sys.executable, "-c", """
from pathlib import Path
import json, sys
from research.experiential_learning.experiments.journal import ObservationJournal
from research.experiential_learning.experiments.regime_recovery import project_history
with ObservationJournal(Path(sys.argv[1]), Path(sys.argv[2])) as journal:
    projection = project_history(journal.observations())
    print(json.dumps(sorted(projection.items())))
""", str(tmp_path), library], text=True)
    assert json.loads(output) == json.loads(json.dumps(sorted(expected.items())))
