# M11.3 — Matched semantic shortlist results

Verified [CI 49058058757](https://github.com/marceloroldao/memoria.ia/actions/runs/49058058757), all six shards and aggregate job 150906407844 passed; isolated structural gate 49058058680 passed. Head b9f5a61be6513a2f86604ef489f4eee6c0739bba. 24 original pilot questions and 24 distinct extension questions, seven arms, 336 evaluations; exact pilot aggregate parity M11.2. Zero provider calls. Frozen BGE and dataset revisions unchanged.

| arm | pilot turns /40 | pilot complete /24 | extension turns /42 | extension complete /24 | combined turns /82 |
|---|---:|---:|---:|---:|---:|
| bm25 |30|16|28|14|58|
| dense_full |37|21|36|19|73|
| hybrid_full |38|22|34|18|72|
| lex_short |34|18|30|15|64|
| session_short |36|20|30|16|66|
| struct_short |34|18|29|15|63|
| struct_session_short |36|20|29|15|65|

| shortlist | pilot candidate gold /40 | extension candidate gold /42 | combined chunks | final gold /82 |
|---|---:|---:|---:|---:|
| lex_short |36|30|2738|64|
| session_short |37|31|2877|66|
| struct_short |35|30|2939|63|
| struct_session_short |37|30|2981|65|

Each shortlist has 48 candidates per question, 12 final turns; all 48 histories together contain 28050 encoded chunks. Candidate chunk reductions: lexical 90.24%, session 89.74%, structural 89.52%, structural+session 89.37%. These are counterfactual work counts, not measured speedup. All histories were actually encoded in full (1661.011 seconds summed document encoding wall time across shards). Structural proposal component 2.915s summed, not including index initialization. Full dense best aggregate annotated turn recall; hybrid best pilot only. On extension, simple lexical/session shortlists retain at least as much gold as structural alternatives with fewer windows. Neither structural shortlist establishes additional benefit at equal candidate cap. No tuning on same samples to claim generalization.

Next M11.4: execute actual subset-only encoding and compare to full-history cold and precomputed-vector query stages. Use unchanged four proposals and same 24 extension IDs to check counterfactual rank parity, actual elapsed work, and retrieval. Same CPU encoder, no external API. This is an implementation/cost audit, not a new independent quality study. Do not claim warm persistent RAG comparison from in-memory query timing alone. No core or BDR modifications.
