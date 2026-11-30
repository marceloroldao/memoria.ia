"""Measure prediction-only recall cost on states rebuilt from native BDR."""

import argparse
import json
import platform
import statistics
import tempfile
import time
from collections import defaultdict
from copy import deepcopy
from functools import partial
from pathlib import Path

from .journal import ObservationJournal
from .prediction import Observation
from .regime_memory import RegimeMemory
from .regime_recovery import DEVELOPMENT_SEEDS, NOISE_RATES, WINDOW, schedule

TIMED_ROUNDS = 32
POLICIES = ("local_only", "recall")


def snapshots(root, library):
    """Save every pre-observation state on the development streams after BDR reopen."""
    for seed in DEVELOPMENT_SEEDS:
        for noise in NOISE_RATES:
            for returning in (True, False):
                case_root = root / f"{seed}-{noise}-{returning}"
                queries = schedule(seed, noise, returning)
                with ObservationJournal(case_root, library) as journal:
                    for step, query in enumerate(queries):
                        observation = Observation(
                            step, query.prefix, query.outcome, f"episode:{step}",
                        )
                        if not journal.append(observation):
                            raise RuntimeError("repeated development observation")
                models = defaultdict(partial(RegimeMemory, WINDOW))
                with ObservationJournal(case_root, library) as journal:
                    for observation in journal.observations():
                        model = models[observation.prefix]
                        yield deepcopy(model)
                        model.admit(observation.outcome)


def measure(states):
    def batch(recall):
        cpu_started = time.process_time_ns()
        started = time.perf_counter_ns()
        answers = [model.predict(recall=recall) for model in states]
        elapsed = time.perf_counter_ns() - started
        cpu_elapsed = time.process_time_ns() - cpu_started
        return answers, {"wall_ns": elapsed / len(states), "cpu_ns": cpu_elapsed / len(states)}

    expected = {name: batch(name == "recall")[0] for name in POLICIES}
    samples = []
    for round_number in range(TIMED_ROUNDS):
        # AB/BA balances first-call effects across rounds.
        order = POLICIES if round_number % 2 == 0 else POLICIES[::-1]
        row = {}
        for name in order:
            answers, row[name] = batch(name == "recall")
            if answers != expected[name]:
                raise RuntimeError("repeated inference changed a prediction")
        row["recall_minus_local_only"] = {
            clock: row["recall"][clock] - row["local_only"][clock]
            for clock in row["recall"]
        }
        samples.append(row)

    summary = {}
    for name in (*POLICIES, "recall_minus_local_only"):
        summary[name] = {}
        for clock in ("wall_ns", "cpu_ns"):
            values = [sample[name][clock] for sample in samples]
            percentiles = statistics.quantiles(values, n=20, method="inclusive")
            summary[name][clock] = {
                "median": statistics.median(values),
                "p05": percentiles[0],
                "p95": percentiles[-1],
            }

    return {
        "queries_per_policy_per_round": len(states),
        "timed_rounds": TIMED_ROUNDS,
        "different_predictions_per_round": sum(
            local != recall for local, recall in zip(*expected.values(), strict=True)
        ),
        "nanoseconds_per_prediction": summary,
        "rounds": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as root:
        states = list(snapshots(Path(root), args.library))
    report = {
        "python": platform.python_version(),
        "architecture": platform.machine(),
        "development_seeds": list(DEVELOPMENT_SEEDS),
        "noise_rates": list(NOISE_RATES),
        **measure(states),
    }
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
