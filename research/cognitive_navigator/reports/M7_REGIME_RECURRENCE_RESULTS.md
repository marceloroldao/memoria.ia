# M7.4 — Recurrence gate and calibration results

Verified [CI 48928676299](https://github.com/marceloroldao/memoria.ia/actions/runs/48928676299), job 150485297224; structural gate 48928676291 passed. Head 2662813e7811f37bb7eb46842ffb450fe7f4b49b. 96 trajectories, 4608 blocks, 110592 predictions per arm, 663552 across arms, zero provider calls. Common historical labels 18432.

| scenario | arm | total | direct | calibration | forced correct | answered at .95 | wrong at .95 |
|---|---|---:|---:|---:|---:|---:|---:|
| all | adaptive | 10991 | 10991 | 0 | 98896 | 71270 | 2046 |
| all | expanded | 16392 | 16392 | 0 | 101296 | 78484 | 2133 |
| all | original | 19497 | 14249 | 5248 | 101141 | 79724 | 2414 |
| all | small | 19040 | 14592 | 4448 | 101326 | 79926 | 2291 |
| all | recurrent | 19563 | 14571 | 4992 | 101073 | 79782 | 2518 |
| all | recurrent_small | 18834 | 14930 | 3904 | 101343 | 80057 | 2250 |
| recurring | adaptive | 4078 | 4078 | 0 | 33368 | 24552 | 684 |
| recurring | expanded | 6136 | 6136 | 0 | 33738 | 26388 | 713 |
| recurring | original | 6633 | 4457 | 2176 | 33787 | 27097 | 715 |
| recurring | small | 6151 | 4759 | 1392 | 33822 | 27145 | 704 |
| recurring | recurrent | 6583 | 4663 | 1920 | 33799 | 27000 | 707 |
| recurring | recurrent_small | 5826 | 4882 | 944 | 33815 | 27042 | 712 |
| churn | expanded | 7524 | 7524 | 0 | 33734 | 25978 | 784 |
| churn | recurrent_small | 10276 | 7316 | 2960 | 33704 | 26897 | 902 |
| stable | expanded and all archive arms | 2732 | 2732 | 0 | 33824 | 26118 | 636 |

Recurring recurrent_small vs expanded: net 310 fewer labels (5.05%), 1254 direct saved vs 944 calibration, 77 extra forced correct, 654 more answered at .95, one fewer wrong. Paired trajectory bootstrap 95% intervals cost/trajectory [-14.6875,-4.59297], forced accuracy [.0008138,.00358073], coverage [.00933092,.02704603], wrong/all [-.00119358,.00113932]. Measured cumulative costs expanded vs recurrent_small at 6/12/24/36/48: 690/973, 1526/2079, 3084/3488, 4630/4707, 6136/5826. Cost crossing lies between observed checkpoints, not necessarily sustained after 48. No net advantage vs cheaper adaptive baseline. Churn recurrent_small vs expanded: +2752 labels, -30 forced correct, +118 wrong at .95; cost and wrong/all intervals exclude zero, forced accuracy interval spans zero. All scenarios combined: +2442 labels, +47 forced correct, +117 wrong at .95. No general superiority; descriptive multiple comparisons, synthetic evidence only. Stable controls had no requests/admissions in 1536 blocks.

Next M7.5: isolate stricter prospective recurrence requirement and context-gated archive activation, with new seeds and a mixed recurrence-to-churn trajectory. Avoid use of generator labels or holdout feedback for gate; no default promotion or BDR persistence before safety assessment.
