# M10.3 — Portfolio results after sharded execution

Verified [CI 49041107966](https://github.com/marceloroldao/memoria.ia/actions/runs/49041107966), all 16 corpus jobs and aggregate job 150850691559 passed; structural gate 49041107965 passed. Workflow commit b0e412a116a8bf087088a03d53b0fc47661f49da; same frozen selectors. 336 query instances, 8 arms, 2688 retrieval evaluations, zero provider calls. All raw witness and read-only checks passed.

| arm | synthetic complete /288 | synthetic gold /864 | authored complete /48 | authored gold /144 |
|---|---:|---:|---:|---:|
| bm25 | 48 | 408 | 12 | 94 |
| anchor | 48 | 480 | 12 | 93 |
| anchor_temporal | 144 | 648 | 24 | 104 |
| anchor_bridge | 0 | 504 | 28 | 107 |
| anchor_combined | 81 | 657 | 26 | 106 |
| old_combined | 0 | 144 | 31 | 119 |
| fusion | 47 | 479 | 31 | 111 |
| fusion_reserve | 47 | 479 | 31 | 111 |

| scoring-only ceiling | synthetic complete /288 | synthetic gold /864 | authored complete /48 | authored gold /144 |
|---|---:|---:|---:|---:|
| best single portfolio arm per query | 144 | 720 | 36 | 128 |
| union of four output lists | 144 | 720 | 40 | 132 |
| union of six output lists | 144 | 720 | 40 | 132 |
| visible pre-output pool | 288 | 864 | 40 | 132 |

The critical synthetic gap is before final-list fusion: all gold is present in visible pre-output candidates, but final-list union contains complete sets for only half of queries. Authored pool leaves 8/48 queries incomplete even with oracle selection. Fusion cannot recover candidates discarded by all constituent outputs. Fusion does not improve on the best fixed strategy in either corpus; reserve yields identical aggregate counts. Synthetic fusion loses 4 BM25 gold and gains 75; authored loses 4 and gains 21. Selection+witness summed time synthetic fusion 3.965s vs anchor_temporal .742s; authored .462s vs old_combined .181s. These exclude navigator construction and corpus ingestion; independent sharded CI timings, no production speed claim. Synthetic union mean 24.77 items, authored 25.25. Old_combined authored lost/new counts 4/29 here vs 8/33 in M10.2, despite identical totals 31 complete,119 gold. Treat as an unresolved per-query reproducibility discrepancy, not exact parity; audit frozen selectors and fixture identities before claiming exact parity. No generalization, real QA or enhanced RAG superiority claim.

Decision: stop final-list fusion; test selection directly from pre-output pool. Use a coherent bounded evidence-region objective and a simple independent ranking control, with query-derived anchors and explicit path/temporal provenance. Same 12 output cap, no gold in selection. Development corpora only; fresh evaluation needed after freezing method. No new grammar, core/BDR changes or provider calls.
