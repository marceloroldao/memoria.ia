# M16.18 — Isomorphic plan reuse and closure of optimization line (2026-12-15)

Base a33f5e334a3a15b04e4f3229a4f24aacc8565f60. Both M16.17 reproduction and isolated structural/native BDR gates passed. Eight frozen schemas unchanged. Three new seeds 1618201–1618203, three template-derived families, nine sessions of twelve snapshots; three randomized paired repeats. Fresh entity and witness identifiers, matched positive and negative evidence fixtures. Independent role permutations and edge order changes except designated anchors; additional typed obligation creates a second topology. These are synthetic template-derived cases, not arbitrary natural-language transfer.

## Controls
Global, ordered-key empty and refined planners, exact-isomorphism conventional compiler, empty-library bounded planner, and refined library planner. All cache arms have two entries per session, LRU; equal capacity by entry count, not memory bytes. Isomorphism cache uses typed degree signature only to shortlist, followed by exact directed predicate/multiplicity bijection and plan slot instantiation. Cached original entry is touched, not replaced with every relabeling. All plans revalidated and all current-snapshot witnesses reconstructed. Cache stores no answers. Meter includes signature construction, candidate reads, exact mapper, contract and cache state changes. Cache mutation only on successful metered execution. No concurrency, durability or byte-bound guarantee.

## Results
| Arm | Work | Median summed latency ms | Planning work |
|---|---:|---:|---:|
| Global | 1152334 | 1803.566 | 6354 |
| Ordered empty | 1043290 | 1952.255 | 90405 |
| Ordered refined | 1240672 | 2107.740 | 107577 |
| Isomorphic compiler | 1028778 | 1719.725 | 68548 |
| Isomorphic empty | 1020532 | 1857.211 | 60302 |
| Isomorphic refined | 1187603 | 2127.857 | 63841 |

All three isomorphism cache arms: 18 direct hits, 72 cross-layout hits, 18 misses, zero evictions. Both ordered caches: zero hits, 108 misses and 90 evictions. 54 positive snapshots; 27 positive cross-layout refined hits with generation-3 provenance. 648 first-repeat exact comparisons (1944 over repeats), 19320 final bindings and 533670 witness factors per arm. 972 budget checks, 933 incomplete; no partial answer or cache mutation on exhaustion. Independent brute-permutation controls: 27 pairs, 9 accepted, 18 rejected, six same-signature nonisomorphic collisions rejected; 81 budget checks, 57 exhausted.

Refined isomorphism versus ordered refined: work -4.28%, latency +0.95%. Versus isomorphic empty: work +16.37%, latency +14.57%. Versus isomorphic compiler: work +15.44%, latency +23.73%. Versus global: work +3.06%, latency +17.98%. Isomorphic empty has lowest measured work; isomorphic compiler lowest measured time. g7_g7 is a favorable stratum for refined reuse but the aggregate and g9_star do not support a general library-specific advantage. Work is an operation-count proxy, not CPU instructions. Timing excludes common evidence preparation and frozen library construction. No LLM/provider calls, no core/BDR changes.

Gate 7/13. Failures: work_vs_ordered (5% target), latency_vs_ordered, work_vs_compiler, work_vs_empty, work_vs_global, strata. Do not promote or acquire generation 4.

## Decision: close M16 micro-optimization line
M16.7–M16.18 establishes exact acquired schema composition, role transfer, bounded refusal and plan reuse on controlled synthetic structures, but the equal-library/cache ablations do not establish a distinct computational benefit of accumulated schemas. Preserve all results, including negative results. Do not continue tuning recognition thresholds to obtain a favorable metric. Next research line M17: experience-guided goal navigation rather than faster execution of already supplied complete constraint graphs. Test partial-goal navigation, discovering relevant evidence and missing obligations without answer labels. Compare fixed exact search, conventional graph-guided policy, acquired procedure policy with frozen training and genuinely held-out structures; compare cost-to-verified-completion and coverage, with witness parity, abstention, and no LLM in core. This is a proposed next experiment, not a demonstrated capability.

Raw SHA-256 f257dc59e404fae0cc4ea4c4eefb58764f5bb245e728ede9eabbdaa8277cbd63. Reproduce: PYTHONPATH=src:. python -m research.cognitive_navigator.isomorphic_plan_reuse_gate. CI verifies deterministic counters and independent oracle assertions, not timing.
