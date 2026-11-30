from research.experiential_learning.experiments.analyze_regime_recovery import paired_bootstrap
from research.experiential_learning.experiments.regime_recovery import RESERVED_SEEDS


def test_paired_bootstrap_preserves_constant_effect_and_seed_mapping():
    values = [-1.25] * len(RESERVED_SEEDS)
    assert paired_bootstrap(values) == {
        "mean": -1.25,
        "interval_95": [-1.25, -1.25],
        "by_seed": dict(zip(RESERVED_SEEDS, values, strict=True)),
    }
