# M3.3 Noisy context — synthetic pilot

Implementation 3601557bd7f68e88b643611d7adc07b08f594dbb. Executed locally using Python stdlib. Canonical SHA-256 fbba8622a6f37ca6f92af40dc49d60d2309cb033c18f891e5c94b2a381b9a204.

112 Boolean hypotheses (constants, unary and essential binary truth tables). 24 seeded episodes per noise level, 72 total. Each episode splits all 32 latent five-bit vectors into 16 training, 8 additional evidence and 8 held-out vectors, with 4/2/8 observations per vector respectively. Independent missingness 10%, sensor flips 0/10/20%, learning label flips 2%; evaluation labels clean. Learner assumes the actual noise rates, uniform independent latent bits and independent evidence likelihood, with complexity prior 2^-arity. Posterior averaged predictions; abstain below 0.9 model confidence. Additional evidence split is fitted, not a separate validation set. All model settings fixed in code; no paid calls.

| Sensor noise | MAP correct/wrong | Posterior correct/wrong | Selective correct/wrong/abstain | Posterior Brier |
|---|---:|---:|---:|---:|
| 0% | 1454/82 | 1446/90 | 1366/0/170 | 0.027140 |
| 10% | 1315/221 | 1307/229 | 850/58/628 | 0.110277 |
| 20% | 1169/367 | 1144/392 | 273/17/1246 | 0.164378 |

Total selective: 2489 correct, 75 wrong, 2044 abstentions; 97.07% accuracy among 2564 emitted predictions, coverage 55.64%. Forced posterior: 711 errors. MAP forced baseline outperforms forced posterior at all three levels; no superiority claim for Bayesian averaging. Selective MAP threshold comparator not included. Brier scores use all predicted probabilities before abstention. No observations and all missing features yields symmetric 0.5 prior.

Limitations: known noise rates, independent noise and uniform latent prior, fixed bounded grammar, repeated correlated observations, only 24 random seeds shared across noise levels, no statistical calibration guarantee, noisy observed vectors may overlap training despite disjoint latent vectors. No real-world inference, BDR integration or online revision tested in this stage. Prior M3.2 native and synthetic workflow 48850471551 and structural gate 48850471382 succeeded. Core/RC4 unchanged. Next: matched selective MAP, confidence calibration on a separate split, estimate unknown sensor reliability, active repeated sensing and compare equal acquisition budgets.
