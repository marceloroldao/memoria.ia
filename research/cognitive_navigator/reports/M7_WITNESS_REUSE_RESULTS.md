# M7.6 — Exact witness reuse results

Verified [benchmark 48956965088](https://github.com/marceloroldao/memoria.ia/actions/runs/48956965088), job 150577118364; structural gate 48956964975 passed. Independent [invariant audit 48957506366](https://github.com/marceloroldao/memoria.ia/actions/runs/48957506366), job 150578840785, and structural gate 48957506332 passed. 256 cases, 2048 exact residuals, six invariants: empty-probe parity, residual exactness, probe cost, holdout isolation, unobserved isolation, repeatability. No provider calls.

128 trajectories, 6144 blocks, 147456 heldout predictions per arm (884736 across arms), common 24576 historical labels.

| arm | direct | calibration | total | forced correct | answered .95 | wrong .95 |
|---|---:|---:|---:|---:|---:|---:|
| adaptive | 15368 | 0 | 15368 | 131309 | 93886 | 2721 |
| expanded | 23222 | 0 | 23222 | 135190 | 105328 | 2944 |
| original | 21566 | 7136 | 28702 | 135036 | 106709 | 3148 |
| reuse | 23994 | 0 | 23994 | 134926 | 105392 | 3110 |
| sham | 25194 | 0 | 25194 | 134967 | 103576 | 2908 |
| external | 22117 | 6384 | 28501 | 135069 | 106968 | 3241 |

Reuse has 798 probe blocks, 6384 residuals and 197 admissions. Reuse vs sham saves 1200 labels, improves coverage, but increases wrong/all; forced accuracy difference inconclusive. Reuse vs external saves 4507 labels, lowers coverage, forced accuracy interval includes zero. Reuse vs expanded +772 labels, -264 forced correct, +166 wrong at .95. Paired bootstrap 95% intervals labels/trajectory [3.6873,8.4303], forced accuracy [-.0026584,-.0009764], wrong/all [.0001695,.0022040].

| scenario | expanded total | reuse total | expanded forced | reuse forced | expanded wrong .95 | reuse wrong .95 |
|---|---:|---:|---:|---:|---:|---:|
| stable | 2662 | 2662 | 33841 | 33841 | 640 | 640 |
| recurring | 6193 | 5797 | 33762 | 33722 | 774 | 782 |
| churn | 7316 | 7980 | 33817 | 33729 | 725 | 743 |
| mixed | 7051 | 7555 | 33770 | 33634 | 805 | 945 |

Recurring savings 396 labels (6.39%), paired interval [-18.0008,-6.5313] labels/trajectory; forced accuracy interval [-.0019803,-.0002170], significant small degradation. Mixed wrong/all increase interval [.0006510,.0074334]. No universal benefit. The forced 8 random probes replace utility-directed checks; this acquisition opportunity cost is real. Blocks are selected using observed signatures; uniform random positions within selected blocks do not guarantee unconditional IID residuals. No deployment promotion.

Next M7.7: accumulate small randomized probe batches across distinct matching blocks before admission; compare per-block reuse, cumulative reuse with matched discard, cumulative ungated signature pooling, and expanded baseline. Fit and challenge from temporally disjoint blocks, bound lifetime probe counts, avoid adding holdout information. Explicitly quantify the tradeoff between delayed admission, verification costs and heterogeneous context contamination. Experimental branch only.
