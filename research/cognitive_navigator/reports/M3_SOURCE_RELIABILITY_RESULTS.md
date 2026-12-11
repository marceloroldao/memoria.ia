# M3.4 Source reliability — synthetic pilot

Implementation 53e13333ecc4f744a565e3bc7c6158d58edd1aec. Executed locally with Python standard library. Canonical SHA-256 f04a39bf138305d17f6986ad62a6123cf0209b4bb2069ff01d98003edf82b568.

192 episodes: all 24 sensor rate permutations times eight seeds. Four conditionally independent binary sensors, teacher-only flip rates 5%, 20%, 45%, 80%, independent missingness 10%, balanced latent target. Each episode has 64 trusted calibration examples and 128 fresh evaluation examples. Learner receives reference labels during calibration only, estimates mismatch probabilities via Beta(1,1) smoothing, ranks by absolute log likelihood ratio, combines log odds and abstains below confidence 0.9. Negative log odds for anticorrelated sources are handled naturally. All arms use exactly three attempted sensor reads per evaluation, including missing readings; calibration cost separate (256 attempted reads per learned episode). Ranking is fixed after calibration, not an adaptive sequential acquisition policy.

| Arm | Correct | Wrong | Abstain | Forced errors | Brier |
|---|---:|---:|---:|---:|---:|
| Naive fixed (assumes 20% error) | 5539 | 1177 | 17860 | 7788 | .222997 |
| Learned fixed | 16280 | 449 | 7847 | 2482 | .074076 |
| Learned ranked | 19519 | 365 | 4692 | 1624 | .046645 |
| Oracle ranked | 20856 | 437 | 3283 | 1620 | .044426 |

24,576 evaluation cases and 73,728 attempted evaluation reads per arm. Learned ranked emitted 19,884 answers, conditional accuracy 98.164%; coverage 80.908%. Forced error reduction vs naive fixed: 79.147%. Mean absolute rate error .039068; most informative sensor ranked first in 192/192 episodes. Oracle is a known-rate reference, not an upper bound on selective precision at unequal coverage. No paid provider calls. Guards: empty calibration, missing readings, anticorrelated reading.

Limitations: synthetic stationary independent symmetric noise, trusted reference labels available for every calibration example, same latent binary variable across sensors, balanced prior, deliberately weak naive baseline, fixed post-calibration ranking, no drift or correlated failures, no new BDR persistence test. The previous M3.3 matched selective MAP comparison remains open; this is a separate source-selection experiment, not a multivariate grammar benchmark. No production/core/RC4 changes. Previous M3.3 CI succeeded (48850985342, 48850985459). Next: drift and shared sensor failure; compare budgeted sequential acquisition and periodic trusted recalibration; then combine with multivariate hypothesis inference and persist calibration evidence.
