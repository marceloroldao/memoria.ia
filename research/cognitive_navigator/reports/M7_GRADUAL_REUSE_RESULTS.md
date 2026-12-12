# M7.7 — Gradual witness accumulation results

Verified [CI 48957818080](https://github.com/marceloroldao/memoria.ia/actions/runs/48957818080), job 150579838231 and structural gate 48957818002 passed. Head 7c127ece45c04b3f37cb39fbe6a92bbf2e172857. 128 trajectories, 6144 blocks, 147456 held-out predictions per arm, zero provider calls, common history 24576 labels.

| arm | direct/total | forced correct | answered .95 | wrong .95 | reused labels | admitted |
|---|---:|---:|---:|---:|---:|---:|
| adaptive | 15331 | 130815 | 92993 | 2816 | 0 | 0 |
| expanded | 23709 | 135071 | 104327 | 2845 | 0 | 0 |
| single | 24211 | 134854 | 105117 | 3065 | 6552 | 201 |
| gradual | 23799 | 135086 | 104574 | 2924 | 3484 | 101 |
| sham | 24228 | 135089 | 104028 | 2846 | 3484 | 0 |
| pooled | 23460 | 135081 | 105073 | 2979 | 3324 | 121 |

Gradual vs single: -412 labels, +232 forced correct, -141 wrong at .95; paired 95% percentile intervals labels/trajectory [-5.5236,-.8828], forced accuracy [.000617,.002706], wrong/all [-.002177,.000203]. Gradual vs expanded: +90 labels, +15 forced correct, +79 wrong; intervals labels/trajectory [-.7891,2.2344], forced accuracy [-.000461,.000685], wrong/all [-.000251,.001336]. No demonstrated equivalence or overall superiority. Gradual vs sham: -429 labels and +546 answered at .95, intervals exclude zero for cost and coverage; forced accuracy and wrong/all inconclusive. Pooled costs 339 fewer labels than gradual but has 55 more wrong at .95; cost interval favors pooled, wrong/all inconclusive. Pooled is a different policy, not a schedule-matched causal test.

| scenario | expanded cost | gradual cost | expanded forced | gradual forced | expanded wrong .95 | gradual wrong .95 |
|---|---:|---:|---:|---:|---:|---:|
| stable | 2802 | 2802 | 33821 | 33821 | 625 | 625 |
| recurring | 6341 | 6049 | 33772 | 33799 | 639 | 655 |
| churn | 7344 | 7528 | 33741 | 33753 | 803 | 821 |
| mixed | 7222 | 7420 | 33737 | 33713 | 778 | 823 |

Recurring -292 labels (-4.60%), interval labels/trajectory [-13.5,-4.687]; forced accuracy and wrong/all intervals span zero. Gradual evidence ledger: 3484 reused = 219*8 used in admission attempts + 1082 expired + 650 pending. 101 admitted; 118 rejected. No extra calibration labels, but forced probes have opportunity cost. All stable controls zero requests/admissions.

Next M7.8: compare forced gradual probes with opportunistic probes that replace an already warranted verification only, and passive retention of utility-selected exact witnesses. Track selection bias, sample yield, and matched discard control. No claim of unbiased calibration for passive samples. Frozen synthetic family and repeated exploratory comparisons limit generalization; no production or BDR change.
