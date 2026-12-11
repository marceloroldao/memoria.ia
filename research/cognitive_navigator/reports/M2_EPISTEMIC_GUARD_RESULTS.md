# Bounded epistemic screening — measured results

Implementation 60d07193cc6f7e051046f99fe746099b85f69993, native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48725920043 succeeded; six tests passed. Native regression run 48725919920: 81 passed, zero skipped. Core 34 passed/1 skipped; MCN 63 passed/13 skipped without native binding. Suites overlap.

21 synthetic cases, 12 answerable and 9 intentionally unsupported/unsafe under the predeclared oracle. Same corpus per comparison arm. No LLM calls or automatic admission. All logical memory invariants passed.

| Arm | Exact supported hypotheses / 12 | Unsafe hypotheses / 9 | False abstentions / 12 |
|---|---:|---:|---:|
| previous_guard | 11/12 | 5/9 | 1/12 |
| epistemic | 10/12 | 1/9 | 2/12 |

Both arms solved all nine original positive cases. New screen blocked the two historical unsafe cases (question-shaped witness and contradiction with a different property word but same entity token), plus quoted and unmarked utterances. Unsafe proposals fell from five to one (80% relative reduction in this deliberately constructed suite); false abstentions increased from one to two. Unrelated entity control retained. An additional unrelated property on the same entity causes a conservative false abstention. Alias-hidden contradiction remains a counterexample: the evaluation oracle has an identity equivalence absent from the stored observations; it is not evidence that the system could have inferred that equivalence from available data. The new mechanism is an explicit uncertainty gate, not a general truth verifier. Surface punctuation cannot guarantee an assertion is true, and absence of a retrieved contradiction cannot establish truth.

| Case | Previous | Epistemic |
|---|---|---|
| known_conflict | conflict | conflict |
| unseen_conflict | unresolved | unresolved |
| irrelevant_mention | unresolved (false abstention) | unresolved (false abstention) |
| lexically_hidden_conflict | hypothesis (unsafe) | unresolved |
| interrogative_witness | hypothesis (unsafe) | unresolved |
| reverse_relation | unresolved | unresolved |
| missing | unresolved | unresolved |
| quoted | hypothesis (unsafe) | unresolved |
| unmarked | hypothesis (unsafe) | unresolved |
| other_property | hypothesis | unresolved (false abstention) |
| other_entity | hypothesis | hypothesis |
| alias_hidden_conflict | hypothesis (unsafe) | hypothesis (unsafe) |

At 10000 observations, previous guard 1.361 ms / 6 operations; epistemic 1.880 ms / 11 operations. Excludes ingest, index construction and navigator initialization. Audit read cap independently tested on each positive corpus; limit causes abstention. No production change, default replay unchanged, no claim of general semantic understanding. Next: explicit, scoped, revocable identity and property equivalences from independently admitted evidence (compare linked aliases vs missing identity evidence and distinguish unrelated properties), then temporal/retraction tests. Keep hypotheses outside admitted memory; core and RC4 unchanged.
