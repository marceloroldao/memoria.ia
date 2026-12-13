# M11.4 — Actual subset encoding audit

Verified [CI 49115492234](https://github.com/marceloroldao/memoria.ia/actions/runs/49115492234), all six jobs and aggregate job 151088822948 passed; structural gate 49115492206 passed. Head 21a247c92b96a8b8c151b8f55ba42c6483a8835f. Same 24 extension questions as M11.3, 42 annotated turns, 38 annotated sessions, 144 output evaluations, 120 independently executed encoding passes. Same data/model digests, zero provider calls and all raw witness/read-only checks passed.

| arm | turns /42 | complete /24 | chunks | cold rank seconds (sum) | query-rank seconds (sum) |
|---|---:|---:|---:|---:|---:|
| dense_full |36|19|14037|927.587|.534067|
| hybrid_full |34|18|14037|928.507|.534067|
| lex_short |30|15|1357|119.908|.525196|
| session_short |30|16|1440|136.508|.523615|
| struct_short |29|15|1471|145.719|.546573|
| struct_session_short |29|15|1494|149.905|.546629|

All 96 actual subset outputs reproduced filtered full-history top12 exactly, including order and membership (288/288 overlaps per arm). Cold rank reduction vs dense_full 87.07%,85.28%,84.29%,83.84%, respectively. Mean cold dense 38.65s, lexical shortlist 5.00s. Mean resident-vector full query component 22.25ms vs shortlist components 21.82–22.78ms, which exclude proposal overhead. No meaningful warm query advantage established. Shared structural setup 6.391s total excluded from cold ranking; witness validation tracked separately. Model load, disk IO, ANN, persistent DB and network not evaluated. Full hybrid shares dense pass. CPU wall times summed across shards, not elapsed CI run time or deployment SLA. The lexical shortlist saves most cold encoding work but loses six annotated turns vs dense full. Structural proposal provides no demonstrated advantage here: fewer hits and more cold cost than lexical/session controls.

Decision: freeze M11 family. Do not optimize more static structural ranking weights on the same dataset. Next investigate goal-conditioned proposal at the language boundary: can an external query decomposition produce complementary evidence with the same final output cap? Keep deterministic structural witness checks separate; distinguish semantic query gains from structural gains, and compare to a non-generative multi-query control. No changes to stable core or BDR, no claim of AGI, answer accuracy, or independent generalization.
