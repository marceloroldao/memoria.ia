# M12.0 — Goal-conditioned query views results

Verified [CI 49117667314](https://github.com/marceloroldao/memoria.ia/actions/runs/49117667314), pin, six retrieval jobs and aggregate job 151093819609 passed; isolated structural gate 49117667187 passed. Head 3469f5a65747c75ba1b9ca54cfe39c30e99c5c6e. Planner Qwen/Qwen2.5-0.5B-Instruct revision 7ae557604adf67be50417f59c2c2f167def9a775. 24 disjoint semantic evaluation questions, five arms, 120 outputs, 39 annotated turns and sessions. Zero external inference calls; raw witnesses and read-only checks passed.

| arm | turns /39 | complete /24 | sessions /39 | complete sessions /24 | words |
|---|---:|---:|---:|---:|---:|
| dense_original |33|20|37|22|21812|
| lexical_views_fusion |30|18|36|21|15966|
| lexical_views_balanced |32|19|37|22|20809|
| planner_views_fusion |33|20|37|22|20116|
| planner_views_balanced |33|20|37|22|21652|

All three top48 candidate pools contained all 39 gold turns and sessions in all 24 cases. Original pool 1152 candidates, lexical union 1908, planner union 1271. Current bottleneck at this budget is final selection, not availability of annotated evidence in the original top48. Pool ceiling uses gold, not runnable accuracy. Only 5/24 plans met combined JSON/length/distinctness validation; 19 fallback to original query twice. Failure categories not logged separately, so cannot identify malformed syntax versus duplicate or content-length rejection. Validity does not establish semantic quality. Planner 608 generated tokens; generation 58.901s summed, planner views 59.786s, original rank .487s, lexical views 1.581s, document stage 734.243s (14091 windows). No improvement in aggregate annotated turn recall or completeness. Planner fusion differs in delivered words, not proven identical selections. No answer accuracy or MCN-specific reasoning claim.

Decision: freeze M12.0. M12.1 isolate planner capacity with identical prompt/validation/fallback and same question IDs using Qwen2.5-1.5B-Instruct, plus a format diagnostic comparing rejection types. Preserve original dense top48 ceiling; if plan generation improves but final selection does not, investigate selection/reranking rather than further expanding search. This is a paired development replication, not independent validation. No stable core/BDR changes.
