import gzip
import json
from pathlib import Path

from research.experiential_learning.experiments.analyze_regime_recovery import (
    analyze, paired_bootstrap,
)
from research.experiential_learning.experiments.regime_recovery import RESERVED_SEEDS


def test_paired_bootstrap_preserves_constant_effect_and_seed_mapping():
    values = [-1.25] * len(RESERVED_SEEDS)
    assert paired_bootstrap(values) == {
        "mean": -1.25,
        "interval_95": [-1.25, -1.25],
        "by_seed": dict(zip(RESERVED_SEEDS, values, strict=True)),
    }


def test_published_reserved_summary_reproduces_from_committed_metrics():
    results = Path(__file__).resolve().parents[1] / "results"
    with gzip.open(results / "regime-recall-reserved.json.gz", "rt", encoding="utf-8") as data:
        computed = analyze(json.load(data))
    published = json.loads(
        (results / "regime-recall-reserved-summary.json").read_text(encoding="utf-8")
    )
    # The in-memory seed keys are integers and JSON stores them as strings.
    assert json.loads(json.dumps(computed)) == published
