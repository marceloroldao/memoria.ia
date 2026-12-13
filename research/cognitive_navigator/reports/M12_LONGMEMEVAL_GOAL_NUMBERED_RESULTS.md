# M12.3 — Numbered goal retrieval results

Verified CI [49131258317](https://github.com/marceloroldao/memoria.ia/actions/runs/49131258317), twelve model/type jobs and aggregate job 151140752084 passed; structural gate 49131258259 passed. Head f1f06f8dde8a2f8cc9e42d9fa89a3bbf443b70fb. 24 reused question IDs per model, 240 outputs; baseline metric parity per case passed. Zero provider calls; all raw witness/read-only assertions passed.

| arm | small turns /39 | small complete /24 | large turns /39 | large complete /24 |
|---|---:|---:|---:|---:|
| dense_original |33|20|33|20|
| lexical_views_fusion |30|18|30|18|
| lexical_views_balanced |32|19|32|19|
| planner_views_fusion |32|19|32|20|
| planner_views_balanced |33|20|33|20|

Small 16/24 accepted, eight format failures; large 24/24 accepted. Both reproduce M12.2 token totals (765 and 775). Planner fusion small paired turn hits: zero gains, one loss, 23 ties. Large: two gains, three losses, 19 ties; complete turns two gains/two losses. Large fusion session complete 23/24 vs 22/24 baseline, but turn recall decreases by one. Balanced planner has identical per-case hit and complete counts, not necessarily identical IDs. Original top48 pool already contains all annotated evidence (39/39,24/24 complete); lexical and planner unions add no gold. Planner generation sums 78.568s small,243.398s large; no benefit justifying cost on these cases. Reused development questions, not independent generalization, no QA or semantic correctness claim.

Decision: stop scaling planners and adding query variants on this sample. M12.4 compare fixed-pool ranking with independent cross-encoder relevance and deterministic session/address diversity. Hold original top48 candidate set and 12-output cap fixed; isolate ranking from search. Same 24 cases are a diagnostic, not a generalization test. No stable core/BDR modifications.
