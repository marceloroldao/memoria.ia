# M10.2 — Authored ambiguous dialogue results

Verified [CI 49015122690](https://github.com/marceloroldao/memoria.ia/actions/runs/49015122690), job 150763303544; structural gate 49015122597 passed. Head cf189a93e6e107bd515e25e683d943cf1b1f9e8c. Frozen M10.1 selectors evaluated on 12 authored fictional cases, two layout seeds at 1000/5000 records, 48 query instances per arm, 144 designated witnesses, 288 retrieval evaluations. Raw witness integrity and read-only invariants passed; zero provider calls.

| arm | complete /48 | gold /144 | unique complete /16 | common complete /16 | implicit complete /16 | lost BM25 gold | new gold |
|---|---:|---:|---:|---:|---:|---:|---:|
| bm25 | 12 | 94 | 8 | 0 | 4 | 0 | 0 |
| anchor | 12 | 93 | 8 | 0 | 4 | 1 | 0 |
| anchor_temporal | 24 | 104 | 8 | 8 | 8 | 6 | 16 |
| anchor_bridge | 28 | 107 | 12 | 8 | 8 | 6 | 19 |
| anchor_combined | 26 | 106 | 12 | 10 | 4 | 6 | 18 |
| old_combined | 31 | 119 | 12 | 15 | 4 | 8 | 33 |

Category complete indirect/temporal/collection/conflict: BM25 8/4/0/0; anchor 8/4/0/0; anchor_temporal 12/4/4/4; anchor_bridge 8/4/8/8; anchor_combined 12/4/4/6; old_combined 12/8/4/7. Category gold: old_combined 36/24/28/31; BM25 32/22/20/20. Anchor methods found at least one gold anchor in 32/48 cases, 60 anchor gold occurrences. BM25 top4 recovered 78/144 gold occurrences, unlike M10.1 (72/864). The old expansion therefore has much stronger initial lexical seeds on these authored cases, a plausible explanation for reversal; no causal proof. Nominal unique collection (Irene) had no query tokens df<=12; temporal common and implicit had rare terms but zero gold anchors. Nominal categories are not measured ambiguity. Temporal implicit lost all four BM25 gold occurrences in every expansion except anchor-only. 12 output documents per query, different word lengths; no token budget or answer-generation claim. Repeated layouts of 12 authored cases do not provide 48 independent linguistic cases. SQLite scratch roots, no core/BDR changes.

M10.3: freeze all selectors and diagnose complementarity with union ceiling and deterministic equal-weight reciprocal rank fusion, plus lexical-reserve fusion. Evaluate M10.1 and M10.2 as development/regression corpora, not untouched external validation. Distinguish candidate availability from output allocation; union ceiling uses gold for analysis only. Count extra candidate exploration and distinguish same output budget from same compute. No claim that fusion is autonomous semantic routing or uniquely MCN; avoid further domain-specific rules.
