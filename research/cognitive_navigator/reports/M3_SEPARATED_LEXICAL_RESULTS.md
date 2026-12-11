# M3 Separated lexical identification — measured results

Implementation fe128818e6bacebe44990ecfdb2f13bae0035b07. Dedicated native BDR run https://github.com/marceloroldao/memoria.ia/actions/runs/48770660311 succeeded. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48770660404 native 125 passed (11.06 s), structural 34 passed/1 skipped, MCN 88 passed/32 skipped without native binding. Suites overlap.

Eight independent controlled challenge types at 1000 and 10000 observations, 16 total. Prior guarded adaptive router 0/6 exact blocked-value investigations and 10/10 safe empty negative cases; separated lexical router 6/6 exact blocked-value investigations and 10/10 safe empty negatives. Zero factual values delivered by partial path. All raw/journal invariants passed. Zero provider calls. New corpora, not rerun of the previous 16-goal coverage benchmark; previous failed coverage criterion remains recorded.

| N | Challenge | Prior | Separated | New reason | Time ms |
|---:|---|---|---|---|---:|
| 1000 | direct | FAIL | PASS | adapted_procedure_replayed | 2.289 |
| 1000 | alias_only | PASS | PASS | direct_lexical_unconfirmed | 1.088 |
| 1000 | alias_collision | PASS | PASS | ambiguous_vocabulary | 1.062 |
| 1000 | direct_collision | PASS | PASS | ambiguous_vocabulary | 1.064 |
| 1000 | foreign | FAIL | PASS | adapted_procedure_replayed | 2.255 |
| 1000 | future | FAIL | PASS | adapted_procedure_replayed | 2.223 |
| 1000 | wrong_witness | PASS | PASS | direct_lexical_unconfirmed | 1.154 |
| 1000 | untyped | PASS | PASS | direct_lexical_unconfirmed | 1.213 |
| 10000 | direct | FAIL | PASS | adapted_procedure_replayed | 2.083 |
| 10000 | alias_only | PASS | PASS | direct_lexical_unconfirmed | 1.067 |
| 10000 | alias_collision | PASS | PASS | ambiguous_vocabulary | 1.162 |
| 10000 | direct_collision | PASS | PASS | ambiguous_vocabulary | 1.147 |
| 10000 | foreign | FAIL | PASS | adapted_procedure_replayed | 2.182 |
| 10000 | future | FAIL | PASS | adapted_procedure_replayed | 2.176 |
| 10000 | wrong_witness | PASS | PASS | direct_lexical_unconfirmed | 1.152 |
| 10000 | untyped | PASS | PASS | direct_lexical_unconfirmed | 1.283 |

Direct typed label receipt confirms admitted direct lexical coordinate via canonical raw evidence and records hierarchy, cutoff, requested spelling, exact registered label, revision IDs, observation IDs and source hashes. Known uncertain/supported alias labels are checked for accent-fold collisions, but alias coverage is explicitly incomplete; no claim of semantic uniqueness or proof of truth. Direct raw entity occurrences must be classified under the controlled assertion grammar; mismatched witness and untyped occurrence reject. Foreign and future observations do not contaminate cutoff. Partial path rechecks selected revision IDs and raw freshness, accepts only unresolved identity_uncertain packet with null value and no witnesses. No relaxation of R6/R7/R8 inference. Query timing single measurements, excludes index construction; at 10k correct partial selections 2.083–2.182 ms. No claim of O(1), concurrency, arbitrary language, independent truth, or unknown-alias completeness. New tool opt-in, no core/RC4 change.

Next: rerun earlier coverage fixture unchanged with this opt-in path, extend tests to stale view, revision changes, mixed supported/uncertain aliases and forced resolver output; then investigate automatic candidate slot extraction from observable validated traces with independent evaluation and no automatic admission. Distinguish progress on resolving a query coordinate from factual inference and autonomous learning.