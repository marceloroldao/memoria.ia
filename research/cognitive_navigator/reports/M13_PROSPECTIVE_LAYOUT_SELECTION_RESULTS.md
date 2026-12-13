# M13.17P — Prospective layout selection results

Verified [CI 49179685755](https://github.com/marceloroldao/memoria.ia/actions/runs/49179685755), native job 151289331467 passed. Head f0767ec601c3a260014cc268b457650bbf65d3ef. Disjoint calibration seeds141701/141702 and evaluation141703/141704,16 cases each;1040 checkpoints,960 update evaluations,320 negative controls per split. Zero provider calls. Separate isolated gate49179685688: structural job151289331256 passed; native-bdr job151289331567 failed on apt Microsoft Ubuntu26.04 package repository HTTP403 (exit100), before test execution. Do not classify the combined CI as entirely green or infer a code regression from that infrastructure failure.

| profile | calibrated fixed | fixed mean | learned mean | oracle mean | wins/ties/losses | oracle hits |
|---|---|---:|---:|---:|---|---:|
| balanced | whole |1|0.9982816|0.8879082|7/4/5|2|
| recovery | whole |1|1|1|0/16/0|16|
| storage | bucket16 |0.7395360|0.7450418|0.7266661|3/10/3|11|
| write | slot |0.7622576|0.9403531|0.6452276|2/6/8|0|

Lower cost is better. Relative to calibrated fixed, balanced -0.17%, recovery tie, storage +0.74%, write +23.36%. No consistent generalization advantage; held-out best fixed bucket16 balanced0.9458927 and write0.6870975 (hindsight, not prospective choices). No fallback. Calibration cost: sum save2.075s, recovery1.406s, WAL12,965,691 bytes across all arms; evaluation2.358s,1.357s,12,828,443 bytes. Fixed execution order, timing noise, small same-family fixtures, synthetic utility weights. Do not claim superiority or deploy unrestricted learned selector. No stable core changes.

Next M13.18P: prospective fresh calibration/evaluation seeds with three matched repetitions and deterministic order randomization; median normalized scores per case. Compare unrestricted selector, calibrated fixed and guarded selector enabled only if leave-one-seed-out improvements are consistent and material on calibration. Freeze before evaluation. Report all profiles even when no activation or gain. No online migration, no hidden tuning, no new cognitive-learning claims.
