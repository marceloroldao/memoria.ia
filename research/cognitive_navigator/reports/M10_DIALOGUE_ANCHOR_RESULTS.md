# M10.1 — Anchor localization results

Verified [CI 49009196325](https://github.com/marceloroldao/memoria.ia/actions/runs/49009196325), job 150743964970; isolated structural gate 49009196242 passed. Head edf733e1f1875b970d2d00cf0db5126916d4a432. 12 synthetic corpora, 288 query instances per arm, 864 designated gold witnesses per arm, 1728 evaluations. Zero provider calls, read-only integrity and raw witness checks passed.

| arm | complete /288 | gold /864 | indirect /216 | temporal /216 | collection /216 | conflict /216 | lost BM25 gold | new gold |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bm25 | 48 | 408 | 72 | 192 | 72 | 72 | 0 | 0 |
| old_combined | 0 | 144 | 0 | 0 | 0 | 144 | 336 | 72 |
| anchor | 48 | 480 | 72 | 192 | 72 | 144 | 0 | 72 |
| anchor_bridge | 0 | 504 | 144 | 144 | 72 | 144 | 48 | 144 |
| anchor_combined | 81 | 657 | 144 | 216 | 144 | 153 | 0 | 249 |
| anchor_temporal | 144 | 648 | 72 | 216 | 144 | 216 | 0 | 240 |

Anchor+temporal complete 50% vs BM25 16.67%, gold recall 75% vs 47.22%, same 12 output documents. Anchor+combined has slightly higher individual gold recall 76.04% but lower complete sets 28.125%. All 288 queries had at least one designated gold anchor (432 anchor gold occurrences), whereas top-four lexical seeds contained only 72 gold witnesses (all conflict). Prior combined displaced 336 BM25 gold witnesses. Temporal anchored complete sets: temporal 72/72, conflict 72/72, collections and indirect 0/72. Fresh and regression each 72/144 complete for anchor+temporal vs 24/144 BM25. Fresh layouts/identifiers repeat templates. No independent linguistic generalization.

Query time summed across 288: BM25 .81805s; anchor_temporal .94342s; mean 2.84 vs 3.28ms, excluding navigator init (~93.54ms vs ~93.58ms per query). Wall clock CI, rotating order; not production retrieval latency. All arms validate raw witnesses. Output record count equal but word counts differ. Old combined double lexical score pass; its expansion count unavailable.

Decision: freeze every M10.1 selector unchanged, evaluate pre-frozen M10.2 authored ambiguous dialogue corpus (commit 978de2e8a95599209dac58ad9b7149ba62764d4a). Explicit synthetic rare names and adjacency favor anchoring; not a claim of MCN superiority over enhanced RAG, natural-language understanding, actual dialogue QA, or BDR scalability. SQLite scratch roots, no core/BDR changes.
