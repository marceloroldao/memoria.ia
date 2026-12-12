# M7.8 — Opportunistic and passive acquisition results

Verified [CI 48958588457](https://github.com/marceloroldao/memoria.ia/actions/runs/48958588457), job 150582272798, isolated structural gate 48958588372: success. Head 0cc1370015c19e215a43b95d9509e6e9a7099ce6. 128 trajectories, 6144 blocks, 147456 held-out predictions per arm, zero provider calls, 24576 common historical labels.

| arm | total checks | forced correct | answered .95 | wrong .95 | reused | admitted |
|---|---:|---:|---:|---:|---:|---:|
| adaptive | 15441 | 130946 | 92159 | 2619 | 0 | 0 |
| expanded | 23579 | 135145 | 104085 | 2949 | 0 | 0 |
| forced | 23569 | 135050 | 104583 | 3086 | 3568 | 104 |
| opportunistic | 23507 | 135054 | 104616 | 3089 | 3510 | 101 |
| passive | 23464 | 135118 | 104762 | 3085 | 3477 | 101 |
| sham | 24033 | 135138 | 103888 | 2943 | 3510 | 0 |

All external calibration zero. Passive vs expanded -115 checks, -27 forced correct, +677 answered, +136 wrong. Paired 95% bootstrap intervals cost/trajectory [-2.2891,.3285], forced accuracy [-.0010308,.0005971], coverage [.0022785,.0069924], wrong/all [.0001492,.0017634]. No equivalence or global cost/accuracy benefit established. Opportunistic vs forced -62 checks, paired interval [-.7734,-.1561] cost/trajectory; negligible accuracy change. Opportunistic vs sham -526 checks but +146 wrong, coverage increases and wrong/all interval excludes zero. Passive vs opportunistic overall cost/forced/coverage/wrong differences inconclusive.

| scenario | expanded cost | passive cost | expanded forced | passive forced | expanded wrong .95 | passive wrong .95 |
|---|---:|---:|---:|---:|---:|---:|
| stable | 2907 | 2907 | 33910 | 33910 | 555 | 555 |
| recurring | 6235 | 6023 | 33759 | 33749 | 765 | 783 |
| churn | 7329 | 7439 | 33672 | 33661 | 820 | 882 |
| mixed | 7108 | 7095 | 33804 | 33798 | 809 | 865 |

Recurring passive saves 212 labels (3.40%), paired cost/trajectory interval [-10.657,-2.687], forced and wrong/all intervals span zero. Churn passive +110 labels and +62 wrong, paired intervals exclude zero for both cost and wrong/all. Stable no requests/admissions. Passive ledger 3477 = 236*8 used +912 expired +630 pending +47 partial discarded. Passive acquisition does not change current-block utility decisions conditional on same archive, but admission changes later inference; selection bias persists. A fixed nominal .95 posterior is not a verified 95% accuracy guarantee. Synthetic label counts exclude CPU and storage costs.

Next M7.9: isolate output trust by replaying the SAME already acquired exact witnesses in an expanded bank with no learned archive. Compare learned output, unlearned replay, and conservative confidence envelope; no extra exact labels. Measure prospective risk/coverage and retrospective matched coverage; avoid any holdout-derived gating or deployment claims. No core changes.
