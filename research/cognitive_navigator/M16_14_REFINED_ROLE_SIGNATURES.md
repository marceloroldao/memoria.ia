# M16.14 — Refined role signatures (2026-12-15)

Base 58901134f2d420e5acc5d7ef49162ec43488c62e. M16.13 and isolated structural CI both passed. Frozen eight-schema library unchanged. Six fresh seeds 1614201–1614206, seven template-derived families, 42 cases, 84 checkpoints (42 truly incomplete using advance(2)), three randomized paired repeats. Compare global resolution, M16.13 bounded planner with incremental mapper, cached typed-degree signatures, and one-round neighbor refinement. All three library arms use identical planning and execution.

## Method
Compute directed typed incident signatures once per role, bucket candidates in original vertex order. Refined arm additionally includes the sorted multiset of each neighbor's incident signature paired with direction and predicate. Histogram inequality rejects; equality only permits exact bijective backtracking. No probabilistic equality, no hash collision acceptance. Preserve original role/candidate order, all pair multiplicities, absence of edges and edge-slot order. Compare identical instantiated plans and matched-parent identities. Signature construction and lookup counted; sorting, hash, tuple comparison and allocation costs not individually instrumented. Timing includes them but excludes common evidence preparation and library construction.

| Arm | Work | Median aggregate latency ms | Mapping attempts | Pair checks |
|---|---:|---:|---:|---:|
| Global | 11165 | 14.054 | 0 | 0 |
| Bounded | 87911 | 181.615 | 4136 | 13512 |
| Cached | 87755 | 149.470 | 4136 | 13512 |
| Refined | 80743 | 130.857 | 1244 | 6284 |

Refinement vs bounded: work -8.15%, time -27.95%, mapping attempts -69.92%, pair checks -53.49%. Vs cached: work -7.99%. All 18 positive compositions preserved, 336 arm/checkpoint exact comparisons (1008 over repeats), 97 final bindings, 2506 witness factors. 210 budget checks (151 incomplete), 42 updates (24 changed), 42 constraint reorderings. Identical plans and parents across the three library arms. No LLM calls.

Independent brute-permutation graph controls: 36 pairs (9 accepted, 27 rejected), including same-degree nonisomorphic cycle partitions, typed parallel/loop cases and degree-preserving random rewires. Exact first instantiated plan parity; 108 capped checks, 91 incomplete. Cached histogram rejects 2; refined rejects 13, remaining cases require exact checking. Aggregate control work bounded/cached/refined 6847/6963/7461, time 18.981/12.051/13.225ms. Thus extra refinement is not always economical; the small control suite regresses in counted work, and time relative to cached. No proof of worst-case complexity improvement. Synthetic template families are not natural-language or real-world generalization.

Gate 12/13: work_vs_global FAIL; all other gates pass locally. Global is still approximately 7.23x cheaper in counted work and 9.31x faster. Do not promote to production or admit generation 4. Next M16.15: calibrate bounded/refined versus global dispatch on disjoint calibration and test seeds; use cheap structural/domain selectivity features, account for dispatch cost, test genuinely different density/domain regimes; track both proof correctness and selected composition coverage (not merely global answer parity). No change to core or BDR. Raw compressed JSON and summary retained. Reproduce with PYTHONPATH=src:. python -m research.cognitive_navigator.refined_role_signature_gate.
