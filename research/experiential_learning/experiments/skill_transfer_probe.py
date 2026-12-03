"""Evaluate equal-budget destination probes with and without source experience."""

import argparse
import json
import random
from collections import Counter
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from .journal import ObservationJournal
from .prediction import Observation
from .skill_transfer import learn_source, world

SEEDS = range(19000, 19256)
ROUNDS = 8
POLICIES = ("fixed", "probe_transfer", "probe_local", "adaptive_local", "probe_adaptive")
METRICS = ("optimal", "reward", "first_optimal", "misleading_negative", "misleading_positive")
COMPARISONS = (
    ("probe_transfer", "fixed"),
    ("probe_transfer", "probe_local"),
    ("probe_transfer", "adaptive_local"),
    ("probe_adaptive", "adaptive_local"),
)


def choose(policy, source, priority, history):
    if policy == "fixed":
        return source
    if not history:
        return source if policy in ("probe_transfer", "probe_adaptive") else priority[0]
    if policy in ("probe_transfer", "probe_local"):
        first = history[0]
        tested = first.prefix[0]
        return tested if first.outcome else next(rank for rank in priority if rank != tested)

    plays = Counter(row.prefix[0] for row in history)
    reward = Counter(row.prefix[0] for row in history if row.outcome)
    return max(priority, key=lambda rank: Fraction(1 + reward[rank], 2 + plays[rank]))


def inspect_policy(policy, source, priority, cases, optimum, library, *, decide=choose):
    history = []
    with TemporaryDirectory(prefix="memoria-probe-") as folder:
        path = Path(folder)
        for start, end in ((0, ROUNDS // 2), (ROUNDS // 2, ROUNDS)):
            with ObservationJournal(path, library) as journal:
                replay = tuple(journal.observations())
                if replay != tuple(history):
                    raise RuntimeError("reopen changed destination history")
                if decide(policy, source, priority, replay) != decide(policy, source, priority, history):
                    raise RuntimeError("reopen changed the next action")
                history = list(replay)
                for step in range(start, end):
                    target, renamed, labels, answer_key, flips = cases[step]
                    rank = decide(policy, source, priority, history)
                    vertex = next(v for v, role in target.roles().items() if role == rank)
                    renamed_vertex = next(v for v, role in renamed.roles().items() if role == rank)
                    if renamed_vertex != labels[vertex]:
                        raise RuntimeError("renaming changed selected action")
                    success = vertex == answer_key[optimum]
                    if success != (rank == optimum):
                        raise RuntimeError("evaluator and projected role disagree")
                    observed = Observation(step, (rank,), int(success != flips[rank]),
                                           f"destination-{step}")
                    journal.append(observed)
                    history.append(observed)

    first = history[0]
    correct_first = first.prefix[0] == optimum
    is_probe = policy in ("probe_transfer", "probe_local", "probe_adaptive")
    return [
        sum(row.prefix[0] == optimum for row in history),
        sum(row.outcome for row in history),
        int(correct_first),
        int(is_probe and correct_first and not first.outcome),
        int(is_probe and not correct_first and first.outcome),
    ]


def trial(seed, library):
    rng = random.Random(seed)
    answer_role = rng.randrange(3)
    _, source = learn_source(rng, answer_role, library)
    if source is None:
        raise RuntimeError("source observations did not resolve to a candidate")
    changed = rng.choice([rank for rank in range(3) if rank != answer_role])
    priority = tuple(rng.sample(range(3), 3))

    templates = []
    for step in range(ROUNDS):
        degrees = tuple(sorted(rng.sample(range(7, 15), 3)))
        target, answer_key = world(rng, step + 2, degrees, triangle=True)
        vertices = sorted({v for edge in target.edges for v in edge})
        labels = dict(zip(vertices, rng.sample(range(12000, 13000), len(vertices)), strict=True))
        templates.append((target, target.remap(labels), labels, answer_key,
                          tuple(rng.random() < 0.1 for _ in range(3))))

    return {
        f"{scenario}_{channel}": {
            policy: inspect_policy(policy, source, priority, cases, optimum, library)
            for policy in POLICIES
        }
        for scenario, optimum in (("compatible", answer_role), ("incompatible", changed))
        for channel, cases in (
            ("clean", [(target, renamed, labels, answer_key, (False,) * 3)
                       for target, renamed, labels, answer_key, _ in templates]),
            ("noise", templates),
        )
    }


def summarize(rows):
    rng = random.Random(41203)
    result = {}
    for cell in rows[0]:
        samples = [row[cell] for row in rows]
        counts = {
            policy: {metric: sum(sample[policy][i] for sample in samples)
                     for i, metric in enumerate(METRICS)}
            for policy in POLICIES
        }
        effects = {}
        for treatment, baseline in COMPARISONS:
            differences = [s[treatment][0] - s[baseline][0] for s in samples]
            denominator = ROUNDS * len(samples)
            draws = sorted(sum(rng.choices(differences, k=len(samples))) / denominator
                           for _ in range(10000))
            effects[f"{treatment}_vs_{baseline}"] = {
                "difference": sum(differences) / denominator,
                "ci95": [draws[250], draws[9749]],
            }
        result[cell] = {"counts": counts, "effects": effects}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [trial(seed, args.library.resolve()) for seed in SEEDS]
    summary = summarize(rows)
    key = "probe_transfer_vs_fixed"
    recovery = summary["incompatible_clean"]["effects"][key]
    preservation = summary["compatible_clean"]["effects"][key]
    result = {
        "seeds": list(SEEDS),
        "rounds_per_policy": ROUNDS,
        "destination_reopens": len(rows) * len(rows[0]) * len(POLICIES),
        "source_reopens": len(rows),
        "metric_order": METRICS,
        "primary_pass": (recovery["difference"] >= 0.20 and recovery["ci95"][0] > 0
                         and preservation["difference"] >= -0.05 and preservation["ci95"][0] > -0.05),
        "summary": summary,
        "cell_order": list(summary),
        "policy_order": POLICIES,
        "per_seed": [[[row[cell][policy] for policy in POLICIES] for cell in summary]
                     for row in rows],
    }
    args.output.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in {"seeds", "per_seed"}}))


if __name__ == "__main__":
    main()
