# Raw-bound property witnesses — measured results

Implementation d347b07a1733808d7fc15c9b201fd042da9c2145; native BDR v1.2.0 RC4, actual R6/R7/R8. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48730894786 succeeded; one specific unit test passed. Structural regression 34 passed/1 skipped; MCN 74 passed/16 skipped without binding. Native regression run 48730894950: 2026-12-11T06:46:29.1408016Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T06:47:08.7350546Z 95 passed in 6.51s
2026-12-11T06:47:08.7666051Z 	Maximum resident set size (kbytes): 86984. Suites overlap.

17 constructed scenarios, 21 query instances, all expected behavior checks passed. Outcomes: 6 hypotheses, 2 conflicts, 13 abstentions. 10 previous typed-only hypotheses were suppressed by raw audit, including one intentional conservative false abstention for an untyped unrelated property. Not 21 correct factual answers, not a representative error rate. No provider calls, logical memory unchanged.

| Case | Cutoff | N | Previous | Bound | Reason | Total ms |
|---|---:|---:|---|---|---|---:|
| direct | 10 | 100 | hypothesis | hypothesis | typed_r8_supported_not_truth | 7.231 |
| other_property | 10 | 100 | hypothesis | hypothesis | typed_r8_supported_not_truth | 7.481 |
| alias_agreement | 10 | 100 | hypothesis | hypothesis | typed_r8_supported_not_truth | 7.022 |
| alias_conflict | 10 | 100 | conflict | conflict | competing_admitted_values | 7.298 |
| untyped_conflict | 10 | 100 | hypothesis | unresolved | unclassified_entity_occurrence | 6.963 |
| untyped_other_property | 10 | 100 | hypothesis | unresolved | unclassified_entity_occurrence | 6.871 |
| wrong_value | 10 | 100 | hypothesis | unresolved | typed_witness_mismatch | 6.906 |
| wrong_lineage | 10 | 100 | hypothesis | unresolved | typed_witness_mismatch | 6.827 |
| wrong_property | 10 | 100 | unresolved | unresolved | typed_witness_mismatch | 6.572 |
| wrong_entity | 10 | 100 | unresolved | unresolved | typed_witness_mismatch | 6.615 |
| missing_observation | 10 | 100 | hypothesis | unresolved | observation_unavailable_at_cutoff | 7.008 |
| foreign_observation | 10 | 100 | conflict | unresolved | observation_unavailable_at_cutoff | 6.922 |
| foreign_untyped | 10 | 100 | hypothesis | hypothesis | typed_r8_supported_not_truth | 7.142 |
| question_witness | 10 | 100 | hypothesis | unresolved | typed_witness_mismatch | 7.005 |
| late_admission | 10 | 100 | hypothesis | unresolved | observation_unavailable_at_cutoff | 7.016 |
| late_admission | 20 | 100 | hypothesis | unresolved | observation_after_admission | 6.811 |
| future_untyped | 10 | 10000 | hypothesis | hypothesis | typed_r8_supported_not_truth | 683.479 |
| future_untyped | 20 | 10000 | hypothesis | unresolved | unclassified_entity_occurrence | 697.564 |
| future_untyped | 30 | 10000 | conflict | conflict | competing_admitted_values | 674.832 |
| future_untyped | 10 | 10000 | hypothesis | hypothesis | typed_r8_supported_not_truth | 698.278 |
| coverage_cap | 10 | 100 | hypothesis | unresolved | entity_coverage_cap | 6.876 |

Verified actual raw source text, canonical observation ID, source ID, occurrence trail and signature, exact controlled role grammar, selected hierarchy and host-provided admission coordinate. Typed unrelated property did not interfere. Wrong value/source/property/entity, nonexistent or foreign observation, interrogative witness, and pre-admission references rejected. Untyped relevant exact entity/alias evidence blocks instead of being silently ignored; known conflicting typed values retained as conflict. In 10000-observation timeline cutoff 10 returns blue; cutoff 20 blocks unclassified green alias witness; cutoff 30 reports conflict after host admission; replay at cutoff 10 returns identical original witnesses. Foreign untyped observations isolated. Both audit caps abstain.

At N=10000, total query times 674.832–698.278 ms, measured preparation 657.441–681.633 ms, final raw audit 0.203–0.267 ms. Preparation includes registry selection, raw read/decompression, reconstruction and navigator/postings build; total also includes cleanup. At N=100 total 6.572–7.481 ms. The new bottleneck is rebuilding and reading the full raw snapshot on every query; no sublinear end-to-end claim. This safety-first baseline should be optimized by reusing a verified scoped prefix and indexed raw witness lookup, with exact result parity and cutoff isolation tests before claiming speed improvements.

Limitations: controlled lexical assertion grammar and explicit host classifications, not general semantic entailment. Identity records are still trusted typed inputs. Exact-token coverage misses implicit references or aliases without identity evidence. Event.sequence is a trusted common admission coordinate in this fixture, not a generic global clock for arbitrary sources. No atomic cross-journal publication, concurrent writer, crash or full historical-world validation. Raw cap 20000 observations, bounded audit. No automatic admission; all supported values remain hypotheses. Core and RC4 unchanged.

Next: create reusable immutable temporal raw evidence view, validate scope/sequence completeness against canonical raw source, use existing postings and direct witness lookup. Compare cold preparation, warm query, memory overhead and exact parity for all prior cases, including future and foreign isolation, bounds and changed raw snapshot. Do not weaken raw coverage or provenance checks to optimize performance.
