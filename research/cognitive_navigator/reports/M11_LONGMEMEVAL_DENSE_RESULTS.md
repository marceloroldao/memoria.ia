# M11.2 — Local dense/hybrid retrieval results

Verified [CI 49051743859](https://github.com/marceloroldao/memoria.ia/actions/runs/49051743859), six CPU shards and aggregate job 150884247512 passed; isolated structural gate 49051743814 passed. Head 344bd82697a10d1254dd46d46f8ef6560d138211. Exact 24 M11.0 pilot IDs, 40 annotated turns and 40 sessions, 144 evaluations. BGE-small-en-v1.5 revision 35baf7769a878409ff46ec41bf2e8f8ae9cc335a, PyTorch 2.8.0+cpu. Zero inference provider calls; canonical volatile observations and raw witness integrity passed.

| arm | turns /40 | all turns /24 | sessions /40 | all sessions /24 | words |
|---|---:|---:|---:|---:|---:|
| bm25 |30|16|34|20|49461|
| bm25_session |32|17|34|20|54840|
| dense |37|21|38|22|23067|
| dense_session |35|20|36|20|40408|
| hybrid |38|22|38|22|37346|
| hybrid_session |37|21|38|22|48654|
| top48 union ceiling (oracle) |40|24|40|24|—|

BM25 exactly matches M11.0 aggregate. Hybrid recall +20 percentage points, complete turn sets +6. Preference 2/7 ->6/7; multi-session 5/8 ->7/8; temporal 8/9 ->9/9; user 3/4 ->4/4; assistant/update unchanged. Session-local expansion helped BM25 but did not help dense/hybrid on these cases. Dense and hybrid used fewer delivered words than BM25, not equal token counts. Encoder: 14013 chunks, 21,523,968 bytes of float32 chunk embeddings in aggregate across separate histories (not database size), document encoding 794.35 s summed wall time across workers, query encoding/ranking .483 s, total dense pipeline 799.11 s, lexical ranking including index construction .766 s. No comparison of warm indexed databases, storage durability or end-to-end QA; large initial CPU cost can be amortized by persistent indexing, which was not tested. All results are on 24 reused development questions, not independent statistical evidence or proof that semantic retrieval solves all problems.

Decision M11.3: test whether structural candidate proposals improve a capped semantic shortlist at matched candidate/turn count, versus lexical shortlist and simple session-local controls. Reuse frozen BGE full ranking only as a diagnostic reference to simulate scoring the proposed subset; distinguish counterfactual chunk reduction from actual elapsed time. Include the original 24 pilot and a distinct 24-question balanced subset of M11.1 remainder, preselected by hash; both development data, latter has not yet had dense retrieval evaluated. Do not modify stable core or incorporate neural model inside it.
