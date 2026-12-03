"""Evaluate whether revisable source evidence improves destination choices."""

import argparse
import json
import random
from fractions import Fraction
from pathlib import Path

from .skill_transfer import learn_source, world
from .skill_transfer_probe import ROUNDS, choose, inspect_policy

SEEDS = range(19300, 19556)
POLICIES = ("uniform", "soft4", "soft16", "adaptive_local", "probe_adaptive")
SOURCE_WEIGHTS = {"uniform": 1, "soft4": 4, "soft16": 16}
METRICS = ("optimal", "observed_reward", "first_optimal")
COMPARISONS = (
    ("soft4", "probe_adaptive"),
    ("soft4", "uniform"),
    ("uniform", "adaptive_local"),
    ("soft16", "soft4"),
)


def choose_with_prior(policy, source, priority, history):
    if policy not in SOURCE_WEIGHTS:
        return choose(policy, source, priority, history)
    scores = {rank: Fraction(SOURCE_WEIGHTS[policy] if rank == source else 1)
              for rank in priority}
    for event in history:
        action = event.prefix[0]
        scores[action] *= 9 if event.outcome else Fraction(1, 9)
    return max(priority, key=scores.__getitem__)


def make_layouts(rng):
    for step in range(ROUNDS):
        degrees = tuple(sorted(rng.sample(range(7, 15), 3)))
        target, answer_key = world(rng, step + 2, degrees, triangle=True)
        vertices = sorted({vertex for edge in target.edges for vertex in edge})
        labels = dict(zip(vertices, rng.sample(range(12000, 13000), len(vertices)), strict=True))
        yield (target, target.remap(labels), labels, answer_key), tuple(
            rng.random() for _ in range(3)
        )


def trial(seed, library):
    rng = random.Random(seed)
    source_answer = rng.randrange(3)
    _, source = learn_source(rng, source_answer, library)
    if source is None:
        raise RuntimeError("source observations did not resolve to one candidate")
    changed = (source_answer + rng.randrange(1, 3)) % 3
    priority = tuple(rng.sample(range(3), 3))
    layouts = tuple(make_layouts(rng))
    output = {}
    for noise in (0, 10, 25):
        cases = [(*layout, tuple(value < noise / 100 for value in draws))
                 for layout, draws in layouts]
        for scenario, optimum in (("compatible", source_answer), ("incompatible", changed)):
            output[f"{scenario}_{noise}"] = {
                policy: inspect_policy(policy, source, priority, cases, optimum,
                                       library, decide=choose_with_prior)[:len(METRICS)]
                for policy in POLICIES
            }
    return output


def summarize(rows):
    rng = random.Random(41203)
    output = {}
    for cell in rows[0]:
        samples = [sample[cell] for sample in rows]
        counts = {
            policy: {metric: sum(sample[policy][i] for sample in samples)
                     for i, metric in enumerate(METRICS)}
            for policy in POLICIES
        }
        effects = {}
        for treatment, comparator in COMPARISONS:
            differences = [sample[treatment][0] - sample[comparator][0] for sample in samples]
            denominator = len(samples) * ROUNDS
            draws = sorted(sum(rng.choices(differences, k=len(samples))) / denominator
                           for _ in range(10000))
            effects[f"{treatment}_vs_{comparator}"] = {
                "difference": sum(differences) / denominator,
                "ci95": [draws[250], draws[9749]],
            }
        output[cell] = {"counts": counts, "effects": effects}
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [trial(seed, args.library.resolve()) for seed in SEEDS]
    summary = summarize(rows)
    key = "soft4_vs_probe_adaptive"
    compatible = summary["compatible_10"]["effects"][key]
    incompatible = summary["incompatible_10"]["effects"][key]
    checks = {
        "compatible": compatible["difference"] >= -0.03 and compatible["ci95"][0] > -0.03,
        "incompatible": incompatible["difference"] >= 0.02 and incompatible["ci95"][0] > 0,
    }
    result = {
        "seeds": list(SEEDS),
        "rounds": ROUNDS,
        "source_reopens": len(rows),
        "destination_reopens": len(rows) * len(summary) * len(POLICIES),
        "checks": checks,
        "primary_pass": all(checks.values()),
        "summary": summary,
        "cell_order": list(summary),
        "policy_order": POLICIES,
        "metric_order": METRICS,
        "per_seed": [[[row[cell][policy] for policy in POLICIES] for cell in summary]
                     for row in rows],
    }
    args.output.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
