"""Paired regime-recovery probe over interleaved opaque prefixes."""

import argparse
import json
import random
import statistics
import sys
import tempfile
from collections import Counter, defaultdict, deque
from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from .journal import ObservationJournal
from .prediction import Observation, TrajectoryCompetition
from .regime_memory import CONFIRM_VOTES, RECALL_WITNESSES, RegimeMemory

DEVELOPMENT_SEEDS = range(2000, 2008)
RESERVED_SEEDS = range(3000, 3032)
NOISE_RATES = (0.0, 0.20, 0.35)
PREFIX_COUNT = 4
WINDOW = 6
HORIZON = 12
STREAK = 4
MODELS = ("history", "reset", "last", "recent", "cumulative", "recall", "local_only")


@dataclass(frozen=True)
class Query:
    prefix: tuple[int, ...]
    phase: int
    offset: int
    outcome: int
    target: int


def schedule(seed, noise, returning):
    """Prepare an immutable paired stream. Only the evaluator sees phase or target."""
    labels = random.Random(seed)
    ordering = random.Random(seed ^ 0xFE19)
    corruption = random.Random(seed ^ 0xA430)
    addresses = iter(labels.sample(range(1 << 48), PREFIX_COUNT * 10))
    queues = []
    for _ in range(PREFIX_COUNT):
        prefix = tuple(next(addresses) for _ in range(labels.randint(1, 6)))
        outcomes = [next(addresses) for _ in range(4)]
        phases = (0, 1, 0 if returning else 2)
        events = deque()
        for phase, index in enumerate(phases):
            target = outcomes[index]
            alternatives = [value for value in outcomes if value != target]
            for offset in range(ordering.randint(HORIZON, 24)):
                value = alternatives[corruption.randrange(len(alternatives))]
                outcome = value if corruption.random() < noise else target
                events.append(Query(prefix, phase, offset, outcome, target))
        queues.append(events)

    while queues:
        # Each round contains one event from every remaining prefix in random order.
        ordering.shuffle(queues)
        for queue in queues:
            yield queue.popleft()
        queues = [queue for queue in queues if queue]


def plurality(counts):
    ordered = counts.most_common(2)
    if not ordered or (len(ordered) == 2 and ordered[0][1] == ordered[1][1]):
        return None
    return ordered[0][0]


class PrefixModels:
    """Run the baseline policy on a local observation clock for each prefix."""

    def __init__(self):
        self.history = TrajectoryCompetition()
        self.reset = TrajectoryCompetition()
        self.window = deque(maxlen=WINDOW)
        self.counts = Counter()
        self.regime = RegimeMemory(WINDOW)

    def predict(self, prefix):
        return {
            "history": self.history.predict(prefix).address,
            "reset": self.reset.predict(prefix).address,
            "last": self.window[-1] if self.window else None,
            "recent": plurality(Counter(self.window)),
            "cumulative": plurality(self.counts),
            "recall": self.regime.predict(recall=True),
            "local_only": self.regime.predict(recall=False),
        }

    def admit(self, observation):
        self.history.admit(replace(observation, step=self.history.cursor))
        self.reset.admit(replace(observation, step=self.reset.cursor))
        self.counts[observation.outcome] += 1
        self.window.append(observation.outcome)
        self.regime.admit(observation.outcome)


def run_pair(seed, noise, returning, root, library, trace=None):
    models = defaultdict(PrefixModels)
    rows = defaultdict(list)
    original = []
    with ObservationJournal(root, library) as journal:
        for step, query in enumerate(schedule(seed, noise, returning)):
            active = models[query.prefix]
            if query.offset == 0 and query.phase:
                active.reset = TrajectoryCompetition()
            predictions = active.predict(query.prefix)
            if trace is not None:
                trace.write(json.dumps({
                    "event": "prediction", "seed": seed, "noise": noise,
                    "returning": returning, "step": step, "prefix": query.prefix,
                    "predictions": predictions,
                }) + "\n")
            observation = Observation(step, query.prefix, query.outcome, f"episode:{step}")
            if not journal.append(observation):
                raise RuntimeError("new experiment observation was a replay")
            if trace is not None:
                trace.write(json.dumps({
                    "event": "observation", "seed": seed, "noise": noise,
                    "returning": returning, "step": step, "outcome": query.outcome,
                    "phase": query.phase, "offset": query.offset, "target": query.target,
                    "lineage": observation.lineage,
                }) + "\n")
            active.admit(observation)
            original.append(observation)
            rows[query.prefix, query.phase].append((predictions, query.outcome, query.target))

    # Replay unchanged observations into the historical policy after a real BDR reopen.
    with ObservationJournal(root, library) as reopened:
        restored = list(reopened.observations())
    replayed = project_history(restored)
    if restored != original or any(
        replayed[prefix] != retained_predictions(active, prefix)
        for prefix, active in models.items()
    ):
        raise RuntimeError("BDR reopen changed the diary or retained predictions")
    return rows


def retained_predictions(active, prefix):
    return {
        "history": asdict(active.history.predict(prefix)),
        "recall": active.regime.predict(recall=True),
        "local_only": active.regime.predict(recall=False),
    }


def project_history(observations):
    """Rebuild prediction state solely from the original observations."""
    models = defaultdict(PrefixModels)
    for observation in observations:
        models[observation.prefix].admit(observation)
    return {prefix: retained_predictions(active, prefix) for prefix, active in models.items()}


def recall_overrides(episodes):
    counts = Counter()
    for episode in episodes:
        for predictions, outcome, target in episode[:HORIZON]:
            if predictions["recall"] != predictions["local_only"]:
                counts["overrides"] += 1
                counts["matched_target"] += predictions["recall"] == target
                counts["gained_correct"] += predictions["recall"] == outcome
                counts["lost_correct"] += predictions["local_only"] == outcome
    return dict(counts)


def metrics(episodes, name):
    correct = errors = abstained = 0
    offsets = []
    for episode in episodes:
        hits = []
        for predictions, outcome, target in episode[:HORIZON]:
            address = predictions[name]
            hits.append(address == target)
            abstained += address is None
            correct += address == outcome
            errors += address is not None and address != outcome
        offset = next((i for i in range(len(hits) - STREAK + 1)
                       if all(hits[i:i + STREAK])), None)
        offsets.append(offset)
    return {"correct": correct, "errors": errors, "abstained": abstained,
            "recovery_offsets": offsets}


def mean_capped_offset(offsets):
    return statistics.mean(HORIZON if value is None else value for value in offsets)


def summarize(per_seed):
    results = {}
    for name in MODELS:
        counts = {key: sum(seed[name][key] for seed in per_seed.values())
                  for key in ("correct", "errors", "abstained")}
        total = sum(counts.values())
        offsets = [value for seed in per_seed.values()
                   for value in seed[name]["recovery_offsets"]]
        results[name] = {
            **counts, "total": total, "accuracy": counts["correct"] / total,
            "error_rate": counts["errors"] / total, "abstention_rate": counts["abstained"] / total,
            "recovered": sum(value is not None for value in offsets),
            "episodes": len(offsets),
            "mean_capped_offset": mean_capped_offset(offsets),
        }
    return results


def paired_deltas(per_seed, reference, controls):
    """Aggregate within seed first so prefixes from one stream stay paired."""
    comparisons = {}
    for name in controls:
        by_seed = {}
        for seed, models in per_seed.items():
            left, right = models[reference], models[name]
            size = len(left["recovery_offsets"]) * HORIZON
            by_seed[seed] = {
                "accuracy": (left["correct"] - right["correct"]) / size,
                "capped_offset": (mean_capped_offset(left["recovery_offsets"])
                                  - mean_capped_offset(right["recovery_offsets"])),
            }
        offsets = [delta["capped_offset"] for delta in by_seed.values()]
        comparisons[name] = {
            "mean_accuracy_delta": statistics.mean(delta["accuracy"] for delta in by_seed.values()),
            "mean_capped_offset_delta": statistics.mean(offsets),
            "faster_seeds": sum(value < 0 for value in offsets),
            "tied_seeds": offsets.count(0),
            "slower_seeds": sum(value > 0 for value in offsets),
            "by_seed": by_seed,
        }
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--split", choices=("development", "reserved"), default="development")
    args = parser.parse_args()
    seeds = DEVELOPMENT_SEEDS if args.split == "development" else RESERVED_SEEDS
    network_attempts = 0

    def reject_network(event, _args):
        nonlocal network_attempts
        if event.startswith("socket."):
            network_attempts += 1
            raise RuntimeError("the experiment cannot access Python sockets")

    sys.addaudithook(reject_network)
    report = {
        "split": args.split, "seeds": list(seeds), "prefixes_per_seed": PREFIX_COUNT,
        "horizon": HORIZON, "streak": STREAK, "recent_window": WINDOW, "scenarios": {},
        "recall_policy": {
            "confirm_votes": CONFIRM_VOTES, "strict_majority": True,
            "consecutive_witnesses": RECALL_WITNESSES,
        },
    }
    with ExitStack() as stack:
        temp = stack.enter_context(tempfile.TemporaryDirectory())
        trace = stack.enter_context(args.trace.open("w")) if args.trace else None
        for noise in NOISE_RATES:
            for returning in (True, False):
                phases = {phase: {} for phase in range(3)}
                overrides = {phase: {} for phase in phases}
                for seed in seeds:
                    root = Path(temp) / f"{noise}-{returning}-{seed}"
                    rows = run_pair(seed, noise, returning, root, args.library, trace)
                    for phase, per_seed in phases.items():
                        episodes = [episode for (_, index), episode in rows.items()
                                    if index == phase]
                        per_seed[seed] = {name: metrics(episodes, name) for name in MODELS}
                        overrides[phase][seed] = recall_overrides(episodes)
                label = "return" if returning else "novel"
                report["scenarios"][f"{label}_{noise:.2f}"] = {
                    "reopen_exact_matches": len(seeds),
                    "phases": {
                        phase: {
                            "totals": summarize(per_seed), "by_seed": per_seed,
                            "paired_history_minus_control": paired_deltas(
                                per_seed, "history", MODELS[1:5],
                            ),
                            "paired_recall_minus_control": paired_deltas(
                                per_seed, "recall", tuple(name for name in MODELS if name != "recall"),
                            ),
                            "recall_overrides_by_seed": overrides[phase],
                        }
                        for phase, per_seed in phases.items()
                    },
                }
    report["python_socket_attempts"] = network_attempts
    args.output.write_text(json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
