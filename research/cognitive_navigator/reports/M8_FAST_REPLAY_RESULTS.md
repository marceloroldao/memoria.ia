# M8.2 — Exact replay specialization results

Verified [CI 48991200127](https://github.com/marceloroldao/memoria.ia/actions/runs/48991200127), job 150685927259; structural gate 48991200050 passed. Head 3155d09f54afb039afea66b2b7c69a0913c7bb8e. Audit 256 cases, 831 checks. 192 trajectories, 9216 blocks, 221184 queries per arm, 1105920 across arms. Zero provider calls or extra replay labels.

| arm | checks | forced correct | answered .95 | wrong .95 | replays | CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| expanded | 31165 | 200950 | 155592 | 5084 | 0 | 85.9722 |
| learned | 31273 | 201004 | 156084 | 5119 | 0 | 87.6304 |
| full | 31273 | 201004 | 153583 | 5035 | 9216 | 166.9310 |
| lazy | 31273 | 201004 | 153583 | 5035 | 1138 | 98.3721 |
| fast_lazy | 31273 | 201004 | 153583 | 5035 | 1138 | 94.1643 |

Posterior/unknown mass/trace/count parity: 9216/9216 blocks, including 2178 empty traces. Zero emission deviations. 7794 archive-empty and 284 no-candidate blocks; 8078 avoided replays. 84 admissions, 3208 reused labels. CPU reduction 43.59% versus full and 4.28% versus lazy; paired descriptive interval fast_lazy-minus-lazy CPU ms/block [-.50547,-.41084]. Fast_lazy still +9.53% CPU vs expanded and +108 checks. Wrong/all interval vs expanded [-.00038430,-.00006330], coverage [-.0114023,-.0065826], selective risk [-.00009684,.00030589], cost/trajectory [-.09388,1.24479]. Not universal learning superiority. Independent noise family guard had 19 more wrong than expanded; no equal-coverage claim. CPU is inference-only on CI, not end-to-end.

Engineering optimization validated in synthetic setting. Stop replay micro-optimization track; preserve experimental reference. M9.0 will investigate durable state continuity and storage contracts first, using actual BDR integration only after verifying the available interface/version. Do not equate archived source-regime distributions with general cognitive skills. No stable core changes.
