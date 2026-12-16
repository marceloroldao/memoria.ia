# M16.17 — Amortized verified plan reuse (2026-12-15)

Base ecdd0d1134034993f2f3d28c68c89d057f5848f6. M16.16 reproduction and isolated native BDR gates passed on pinned Ubuntu 24.04. Frozen eight-schema library unchanged. Three new seeds 1617201–1617203, three template-derived graph families, nine sessions of 12 snapshots, three randomized paired repeats. Each snapshot uses fresh entity and evidence identifiers; evidence alternates between matched positive and negative fixtures. Three topology variants: original ordered obligations, reversed edge order, and additional typed obligation. No answer reuse. Evidence configurations derive from paired synthetic fixtures, not independently sampled real-world observations.

Compare global direct, conventional compiler cached, bounded empty-library cached, refined library cold and refined library cached. Identical executor and mandatory full structural contract validation on every solve including cache hits. Equal per-session LRU capacity two entries, keyed by role count and exact ordered typed edge tuple. Each cache belongs exclusively to one immutable planner/library arm. Entries contain only plan tree and parent schema identifiers. Charge key traversal, lookup, hit/miss, contract, admission/touch and eviction. Commit cache mutation only after successful metered execution. No durable or concurrent cache guarantees. Sorting, hashing, allocations and interpreter work are not individually metered; timing includes them, excluding common evidence preparation and library construction. Entry limit is not a byte bound.

| Arm | Work | Median summed latency ms | Planning work |
|---|---:|---:|---:|
| Global | 562399 | 643.044 | 6354 |
| Compiler cached | 650327 | 795.491 | 64102 |
| Empty library cached | 629785 | 788.695 | 43560 |
| Refined cold | 770030 | 988.463 | 105572 |
| Refined cached | 715420 | 860.990 | 50827 |

Refined cached vs cold: planning work -51.86%, total work -7.09%, time -12.90%. Against equally cached empty library: work +13.60%, latency +9.17%. Against cached compiler: work +10.01%, latency +8.23%. Global remains cheapest overall. All three cache arms have identical 63 hits, 45 misses, 27 evictions. 45 snapshots use changed ordering or additional typed obligation. 54 positive snapshots, 27 positive cache hits with generation-3 parent provenance; 108 cached-vs-cold identical plan and parent comparisons, 540 first-repeat exact witness comparisons (1620 over repeats), 10740 bindings and 286326 factors per arm. 972 capped solves, 876 incomplete; failed capped solves return no bindings and leave copied cache state unchanged. Independent reference oracle; returned relation witness IDs belong to current snapshot and full factor equality verified. No provider or LLM calls.

Gate 9/13. Failures: work_vs_compiler, work_vs_empty, work_vs_global, strata. Do not promote or acquire generation 4. Plan reuse is supported; a specific performance advantage from learned schemas over equally cached conventional planning is not. Next M16.18: test reusable role-normalized procedure plans across permuted role/edge layouts, with an equally capable exact-isomorphism cache control. Separate exact ordered-key baseline from cross-layout transfer; include fresh witnesses, nonisomorphic collisions and changed predicates, budgets and complete mapping/validation overhead. If gains remain absent, stop micro-optimization and report limitation rather than forcing reuse. No claim of long-context/RAG or general intelligence benefit.

Raw SHA-256 9c61b7706287e930d9feee6e0b82671e2e1aa0b382d896a06cddcec2add41c23. Reproduce: PYTHONPATH=src:. python -m research.cognitive_navigator.amortized_plan_reuse_gate. CI checks deterministic counters, parent traces and witness assertions, not timing.
