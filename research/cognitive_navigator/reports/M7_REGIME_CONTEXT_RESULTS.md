# M7.5 — Contextual activation results

Verified [CI 48955601783](https://github.com/marceloroldao/memoria.ia/actions/runs/48955601783), job 150572736167; isolated structural gate 48955601672 passed. Head 84d37f46f3ecbb9e41db170d69bb90be293712d4. 128 trajectories, 6144 blocks, 147456 predictions per arm, zero provider calls. Common historical labels 24576.

| scenario | arm | total | direct | calibration | forced correct | answered .95 | wrong .95 |
|---|---|---:|---:|---:|---:|---:|---:|
| all | adaptive | 15327 | 15327 | 0 | 130167 | 91414 | 2597 |
| all | expanded | 23472 | 23472 | 0 | 135026 | 104310 | 2878 |
| all | original | 28937 | 21977 | 6960 | 135050 | 106401 | 3181 |
| all | strict | 28492 | 22828 | 5664 | 135092 | 105637 | 3068 |
| all | context | 31380 | 22804 | 8576 | 134891 | 105027 | 3082 |
| all | strict_context | 29809 | 23169 | 6640 | 135005 | 104736 | 2973 |
| recurring | expanded | 6082 | 6082 | 0 | 33709 | 26040 | 714 |
| recurring | original | 6287 | 5199 | 1088 | 33806 | 26691 | 741 |
| recurring | strict | 6338 | 5698 | 640 | 33780 | 26327 | 709 |
| recurring | context | 8186 | 5690 | 2496 | 33718 | 26174 | 729 |
| recurring | strict_context | 6934 | 5894 | 1040 | 33711 | 26063 | 712 |
| churn | expanded | 7343 | 7343 | 0 | 33802 | 26298 | 796 |
| churn | strict_context | 9990 | 7254 | 2736 | 33780 | 26601 | 847 |
| mixed | expanded | 7245 | 7245 | 0 | 33715 | 25840 | 750 |
| mixed | strict_context | 10083 | 7219 | 2864 | 33714 | 25940 | 796 |
| stable | expanded/all archive arms | 2802 | 2802 | 0 | 33800 | 26132 | 618 |

M7.4 recurring net savings did not replicate on new seeds: original +205 labels vs expanded, paired interval per trajectory [-2.1883,15.0016], inconclusive cost difference; forced accuracy interval [.0005425,.0048828]. All archive arms cost more than expanded overall, with increased wrong/all. Strict_context reduces errors vs strict descriptively but overall wrong/all interval spans zero; mixed interval [-.0037977,-.0001899] at cost of lower coverage and higher verification. Context reduces active archive blocks 3635 to 1047 vs original; requests rise 435 to 536, consistent with but not proving a recalibration loop. No default promotion. No real-world or BDR persistence yet.

M7.6: investigate reuse of exact direct witnesses for learning instead of paying separately for independent calibration. Randomly select a fixed subset of direct checks when a prospective recurrence gate fires; compare same acquisition with discarded residuals, external calibration, and no learning. Account for selection bias and use only future-block archive admission. No claim of independent calibration equivalence.
