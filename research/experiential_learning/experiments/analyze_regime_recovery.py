"""Analyze the frozen reserved-seed comparison at the level of paired seeds."""

import argparse
import gzip
import json
import random
import statistics
from pathlib import Path

from .regime_memory import CONFIRM_VOTES, RECALL_WITNESSES
from .regime_recovery import HORIZON, MODELS, NOISE_RATES, PREFIX_COUNT, RESERVED_SEEDS, STREAK, WINDOW

BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 41203


def paired_bootstrap(values):
    """Percentile interval. Each value aggregates all contexts/noise for one seed."""
    rng = random.Random(BOOTSTRAP_SEED)
    means = [statistics.mean(rng.choices(values, k=len(values)))
             for _ in range(BOOTSTRAP_SAMPLES)]
    percentiles = statistics.quantiles(means, n=200, method="inclusive")
    return {
        "mean": statistics.mean(values),
        "interval_95": [percentiles[4], percentiles[194]],
        "by_seed": dict(zip(RESERVED_SEEDS, values, strict=True)),
    }


def analyze(report):
    expected = {
        "split": "reserved",
        "seeds": list(RESERVED_SEEDS),
        "prefixes_per_seed": PREFIX_COUNT,
        "horizon": HORIZON,
        "streak": STREAK,
        "recent_window": WINDOW,
        "recall_policy": {
            "confirm_votes": CONFIRM_VOTES, "strict_majority": True,
            "consecutive_witnesses": RECALL_WITNESSES,
        },
        "python_socket_attempts": 0,
    }
    if any(report[key] != value for key, value in expected.items()):
        raise ValueError("result does not match the frozen evaluation protocol")
    contrasts = {}
    totals = {}
    for transition in ("return", "novel"):
        delays = {seed: [] for seed in RESERVED_SEEDS}
        for noise in NOISE_RATES:
            label = f"{transition}_{noise:.2f}"
            scenario = report["scenarios"][label]
            if scenario["reopen_exact_matches"] != len(RESERVED_SEEDS):
                raise ValueError(f"incomplete BDR retention verification: {label}")
            phase = scenario["phases"]["2"]
            paired = phase["paired_recall_minus_control"]["local_only"]["by_seed"]
            for seed, offsets in delays.items():
                offsets.append(paired[str(seed)]["capped_offset"])
            models = phase["totals"]
            if set(models) != set(MODELS) or any(
                model["total"] != len(RESERVED_SEEDS) * PREFIX_COUNT * HORIZON
                for model in models.values()
            ):
                raise ValueError(f"incomplete case counts: {label}")
            totals[label] = {
                "models": models,
                "recall_minus_controls": {
                    name: {key: value for key, value in pair.items() if key != "by_seed"}
                    for name, pair in phase["paired_recall_minus_control"].items()
                },
                "overrides": {
                    key: sum(counts.get(key, 0) for counts in phase["recall_overrides_by_seed"].values())
                    for key in ("overrides", "matched_target", "gained_correct", "lost_correct")
                },
                "reopen_exact_matches": scenario["reopen_exact_matches"],
            }
        contrasts[transition] = [statistics.mean(offsets) for offsets in delays.values()]
    contrast_results = {
        "return": paired_bootstrap(contrasts["return"]),
        "novel": paired_bootstrap(contrasts["novel"]),
        "specificity": paired_bootstrap([
            early - novel for early, novel in zip(contrasts["return"], contrasts["novel"], strict=True)
        ]),
    }
    return {
        **expected,
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED},
        "delay_contrasts_recall_minus_local_only": contrast_results,
        "return_acceleration_supported": contrast_results["return"]["interval_95"][1] < 0,
        "phase_2": totals,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    opener = gzip.open if args.input.suffix == ".gz" else open
    with opener(args.input, "rt", encoding="utf-8") as handle:
        summary = analyze(json.load(handle))
    args.output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
