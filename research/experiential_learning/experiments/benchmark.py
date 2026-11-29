"""Paired, prequential prediction experiments with opaque structural addresses."""

import argparse
import csv
import json
import random
import resource
import statistics
import sys
import tempfile
import time
from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from .journal import ObservationJournal
from .prediction import Observation, TrajectoryCompetition

BLOCK = 32
SCENARIOS = {
    "stationary_75": ((0, 0, 0), 0.75),
    "return_100": ((0, 1, 0), 1.0),
    "return_80": ((0, 1, 0), 0.80),
    "unpredictable_25": ((None, None, None), 0.25),
}
MODELS = ("adaptive", "cumulative", "frozen", "last", "random")


class Environment:
    def __init__(self, seed, dominant, probability):
        self.random = random.Random(seed)
        width = self.random.randint(1, 6)
        addresses = self.random.sample(range(1 << 48), width + 4)
        self.prefix = tuple(addresses[:width])
        self.alphabet = tuple(addresses[width:])
        self.dominant = dominant
        self.probability = probability

    def target(self, step):
        index = self.dominant[step // BLOCK]
        return None if index is None else self.alphabet[index]

    def observe(self, step):
        target = self.target(step)
        choices = tuple(address for address in self.alphabet if address != target)
        outcome = (
            target if target is not None and self.random.random() < self.probability
            else self.random.choice(choices)
        )
        return Observation(step, self.prefix, outcome, f"episode:{step}")


def benchmark_seed(seed, scenario, root, library, trace):
    world = Environment(seed, *SCENARIOS[scenario])
    model = TrajectoryCompetition()
    cumulative = TrajectoryCompetition(half_life=None)
    frozen = TrajectoryCompetition()
    control_random = random.Random(seed ^ 0xADF034)
    last = None
    rows, original, durations = [], [], []
    retention = None
    storage_bytes = {}

    def emit(event, **fields):
        if trace:
            trace.write(json.dumps({
                "event": event, "seed": seed, "scenario": scenario, **fields,
            }) + "\n")

    with ExitStack() as stack:
        journal = stack.enter_context(ObservationJournal(root, library))
        for step in range(3 * BLOCK):
            if step == 2 * BLOCK:
                expected = model.predict(world.prefix)
                stack.close()
                journal = stack.enter_context(ObservationJournal(root, library))
                restored = list(journal.observations())
                model = TrajectoryCompetition()
                for observation in restored:
                    model.admit(observation)
                retention = restored == original and model.predict(world.prefix) == expected
                if not retention:
                    raise RuntimeError("durable replay changed observations or predictions")

            start = time.perf_counter_ns()
            active = model.predict(world.prefix)
            durations.append(time.perf_counter_ns() - start)
            predictions = {
                "adaptive": active.address,
                "cumulative": cumulative.predict(world.prefix).address,
                "frozen": frozen.predict(world.prefix).address,
                "last": last,
                "random": control_random.choice(world.alphabet),
            }
            emit("prediction", step=step, models=predictions, evidence=asdict(active))
            observation = world.observe(step)
            assessment = active.compare(observation.outcome)
            emit("observation", observation=asdict(observation), assessment=assessment)
            if not journal.append(observation):
                raise RuntimeError("new experiment observation was a replay")
            model.admit(observation)
            cumulative.admit(observation)
            if step < BLOCK:
                frozen.admit(observation)
            last = observation.outcome
            original.append(observation)
            rows.append((predictions, observation.outcome, world.target(step), assessment))
            if (step + 1) % BLOCK == 0:
                storage_bytes[step + 1] = sum(
                    file.stat().st_size for file in root.rglob("*") if file.is_file()
                )
        if list(journal.observations()) != original:
            raise RuntimeError("durable observation history diverged")
    return rows, durations, retention, storage_bytes


def score(rows, name):
    correct = sum(p[name] == outcome for p, outcome, _, _ in rows)
    unknown = sum(p[name] is None for p, _, _, _ in rows)
    errors = len(rows) - correct - unknown
    return {
        "accuracy": correct / len(rows), "unknown_rate": unknown / len(rows),
        "error_rate": errors / len(rows),
        "conditional_accuracy": correct / (correct + errors) if correct + errors else None,
        "count": len(rows),
    }


def first_stable(rows, name):
    """New observations consumed before the first run of four target predictions."""
    hits = [p[name] == target for p, _, target, _ in rows]
    return next((i for i in range(len(hits) - 3) if all(hits[i:i + 4])), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--seeds", type=int, default=32)
    parser.add_argument("--first-seed", type=int, default=1000)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--curve", required=True, type=Path)
    parser.add_argument("--trace", type=Path)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")

    external_calls = 0

    def reject_network(event, _args):
        nonlocal external_calls
        if event in {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo"}:
            external_calls += 1
            raise RuntimeError("the experiment cannot access the network")

    sys.addaudithook(reject_network)
    start = time.process_time()
    summary = {}
    seeds = range(args.first_seed, args.first_seed + args.seeds)
    with ExitStack() as stack:
        curve = csv.writer(stack.enter_context(args.curve.open("w", newline="")), lineterminator="\n")
        curve.writerow(("scenario", "step", "model", "accuracy", "unknown_rate", "error_rate"))
        trace = stack.enter_context(args.trace.open("w")) if args.trace else None
        for scenario in SCENARIOS:
            runs, durations, sizes = [], [], []
            reopened = 0
            for seed in seeds:
                with tempfile.TemporaryDirectory() as root:
                    rows, timings, retention, size = benchmark_seed(
                        seed, scenario, Path(root), args.library, trace,
                    )
                runs.append(rows)
                durations.extend(timings)
                reopened += retention
                sizes.append(size)
            flat = [row for run in runs for row in run]
            for step in range(3 * BLOCK):
                for name in MODELS:
                    point = score([run[step] for run in runs], name)
                    curve.writerow((scenario, step, name, point["accuracy"],
                                    point["unknown_rate"], point["error_rate"]))
            summary[scenario] = {
                "models": {name: score(flat, name) for name in MODELS},
                "blocks": [
                    {name: score([row for run in runs for row in run[i:i + BLOCK]], name)
                     for name in MODELS}
                    for i in range(0, 3 * BLOCK, BLOCK)
                ],
                "reopen_exact_matches": reopened,
                "inference_us_p50": statistics.median(durations) / 1000,
                "inference_us_p95": sorted(durations)[(95 * len(durations) - 1) // 100] / 1000,
                "bdr_bytes_median_by_observation_count": {
                    count: statistics.median(size[count] for size in sizes)
                    for count in (BLOCK, 2 * BLOCK, 3 * BLOCK)
                },
                "adaptive_assessments": dict(Counter(row[3] for row in flat)),
            }
            if scenario.startswith("return"):
                summary[scenario]["adaptation_offsets_by_seed"] = {
                    name: [[first_stable(run[i:i + BLOCK], name) for run in runs]
                           for i in (0, BLOCK, 2 * BLOCK)] for name in MODELS
                }
            summary[scenario]["paired_adaptive_advantage_vs_cumulative_by_seed"] = [
                score(run, "adaptive")["accuracy"] - score(run, "cumulative")["accuracy"]
                for run in runs
            ]
    report = {
        "first_seed": args.first_seed, "seeds": args.seeds, "block_size": BLOCK,
        "policy": {"half_life": 6, "min_share": 0.58, "min_independent_lineages": 2},
        "scenarios": summary, "cpu_seconds": time.process_time() - start,
        "process_peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "external_calls": external_calls, "llm_calls": 0,
    }
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
