# M10.0 — Dialogue evidence retrieval results

Verified [CI 49007382028](https://github.com/marceloroldao/memoria.ia/actions/runs/49007382028), job 150738042567; isolated structural gate 49007381952 passed. Head 696eda5aac6ec58c9318f5bc7508a099c61b6da8. Actual canonical observations, structural index and RefinedNavigator with SQLite. Six corpora (3 seeds x 1000/5000 records), 144 query instances per arm, 576 evaluations; each query has three designated supporting records, maximum 12 retrieved records. All raw witness and read-only integrity assertions passed. Zero provider calls.

| arm | complete /144 | designated gold recovered /432 | indirect /108 | temporal /108 | collection /108 | conflict /108 |
|---|---:|---:|---:|---:|---:|---:|
| bm25 | 24 | 204 | 36 | 96 | 36 | 36 |
| bridge | 0 | 180 | 0 | 72 | 36 | 72 |
| temporal | 0 | 72 | 0 | 0 | 0 | 72 |
| combined | 0 | 72 | 0 | 0 | 0 | 72 |

Each size/seed reproduced the same counts. All arms delivered 1728 records total. M10.0 hypothesis failed: no advantage from the fixed allocation to expansion. Top-four lexical seed restriction and displacement of lower-ranked relevant lexical records are plausible mechanisms, not yet independently measured. Indirect bridge found none of its gold records; temporal expansion can follow unrelated neighboring records. BM25 itself only recovered all designated evidence for 24 temporal queries. No answer generation, no natural dialogue or dense retrieval; three seeds and repeated templates not independent linguistic generalization. Construction is O(N), measured separately, not production latency.

Decision M10.1: quantify initial seed coverage and loss of BM25 gold on expansion; compare a rare-query-address anchoring baseline, then bounded two-hop bridge and local temporal expansion, with lexical reserve. Match final 12-record budget; report examined records separately. Use unchanged fixture on regression seeds and fresh seeds, do not tune on fresh results. Rare exact anchor is an experimental heuristic, not semantic entity resolution. No new domain grammar or core modification.
