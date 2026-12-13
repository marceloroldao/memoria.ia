# M12.4 — Fixed-pool selection results

Verified [CI 49133956182](https://github.com/marceloroldao/memoria.ia/actions/runs/49133956182), six retrieval jobs and aggregate job 151145973056 passed; isolated structural gate 49133955881 passed. Head 5d023e31badf2c129de4003b35ba869f1b962833. 24 reused questions, 144 evaluations, same 48 candidates and 12 final turns per arm. Original dense baseline reproduced M12.0. Pool ceiling 39/39 annotated turns and sessions, all 24 complete. Raw witness and read-only integrity passed.

| arm | turns /39 | complete turns /24 | sessions /39 | complete sessions /24 | words |
|---|---:|---:|---:|---:|---:|
| dense |33|20|37|22|21812|
| dense_address |33|20|37|22|22014|
| dense_session |30|18|39|24|17838|
| cross |37|22|39|24|27069|
| cross_address |37|22|39|24|27069|
| cross_session |34|19|39|24|23469|

Cross vs dense: four queries gain, one loses, 19 tie on turn count; three gain, one loses, 20 tie on complete sets. Net +4 turns, +2 complete sets, +2 sessions. Multi-session 6/11 ->9/11, user facts 3/4 ->4/4; other category totals unchanged. Address diversity ties base in each case on evidence metrics, not proven identical selected IDs. Session novelty sacrifices turns while raising dense session coverage, illustrating that locating relevant sessions is not sufficient. Cross reclassification is an external learned relevance control, not a demonstrated structural improvement.

1208 query/document window pairs, cross stage 29.001s summed (~1.21s/query), original resident-vector query rank .461s (~19.2ms/query), shared core setup 5.781s, document encode 712.763s. Cross delivers 24.1% more words than dense at equal turn cap. Timing excludes model load and is descriptive. No paid provider calls; no answer generation, no independent validation, no persistent database or deployment cost measurement.

Decision: freeze M12.4. M12.5 evaluates six unchanged arms on 48 distinct questions, eight per type, excluding all 72 prior dense-development IDs. These were included in the aggregate M11.1 lexical evaluation, so disjoint semantic evaluation sample, not an independent dataset. Do not require perfect top48 ceiling on new cases. Record paired differences and uncertainty, and separate pool misses from selection misses. No core/BDR modifications.
