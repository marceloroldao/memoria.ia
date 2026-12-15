# M16.13 — Bounded separator recognition (2026-12-15)

Base: 2761fab4316420d112555265ddac5e23b821989f. Frozen eight-schema library, unchanged evidence executor and core/BDR. No new schema acquisition. Six fresh seeds (1613201–1613206), seven synthetic families inherited from M16.12, 42 cases, 84 checkpoints, three randomized repeats. Whole-goal families are template-derived; fresh evidence and identifiers do not establish arbitrary domain transfer.

## Method
Single lowlink DFS finds articulation vertices; compute branches only for actual cuts. Partition typed edge slots in one scan per selected candidate using component ownership. Rank lower bound assumes every size hint matches exactly; prune only when the optimistic lexicographic rank cannot improve the verified best. Exact matcher and structural contract unchanged. Per-plan probe cache only. Requires trusted, loop-free constraint graphs in the current experiment; recursive DFS is not a production-scale stack bound. Meter is an operation proxy, not CPU instruction count.

| Arm | Work | Median summed latency (ms) | Planning work |
|---|---:|---:|---:|
| Global | 21260 | 28.819 | 1824 |
| Fixed | 120322 | 203.456 | 83816 |
| M16.12 aware | 170628 | 326.079 | 136238 |
| M16.13 bounded | 102816 | 217.156 | 68426 |

Versus aware: work -39.74%, latency -33.40%, planning work -49.77%; 228 pruned candidate separators; pair checks 35902 -> 12478. Versus fixed: work -14.55%, latency +6.73%. Global still much cheaper. Seven strata within 10% of aware, but g9_star work 27400 vs fixed 23308. Identical selected plans and parent identities in all 84 checkpoints (252 with repeats). 336 exact proof comparisons (1008 with repeats); 107 final bindings, 2837 witness factors. Positive composition fixed 12/18, aware and bounded 18/18. Zero reuse in typed/cross negative controls; disjoint product not counted as connected. 210 capped runs, 150 incomplete without partial output. 42 temporal updates, 21 changed outcomes; 42 reorder and 42 empty-library fallbacks.

The timed partial checkpoints at advance(4) happened to be complete on this fixture. Separate untimed control with advance(1,2,3): 126/126 incomplete and exact relative to partial oracle, no unique status. CI reproduces this control. No claims about production safety, natural language, long context or RAG.

Gate: 12/13, fails work_vs_global; do not promote or acquire generation 4. Next: prefilter exact role mappings using a stronger safe structural signature, and evaluate dispatch based on measured selectivity using independent training/test strata; keep all proof obligations. No LLM calls.

Raw: m16_13_heldout_raw.json.gz.b64; decode then decompress. Summary records SHA-256 of raw JSON. Reproduce: PYTHONPATH=src:. python -m research.cognitive_navigator.bounded_separator_recognition_gate.
