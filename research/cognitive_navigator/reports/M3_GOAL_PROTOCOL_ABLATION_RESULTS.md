# M3 Goal completion and vocabulary ablation — measured results

Implementation 6122479fd557386a524b3b98fc4b5fdc3b99a962; paid trigger restored to manual-only in 55f2fee58fd97a11b222ab9ab75c3455d42fb957. Dedicated live run https://github.com/marceloroldao/memoria.ia/actions/runs/48765277406 succeeded, four unit tests passed (two existing, two new). Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48765277249 native 115 passed, 14.79 s, peak 87544 KiB for regression process; structural 34 passed/1 skipped, MCN 78 passed/32 skipped without native binding. Suites overlap.

Same eight synthetic Portuguese objectives, fresh randomized identifiers and values shared by all three arms, 1000 native BDR committed observations, fixed admission horizon, actual R6/R7/R8 with raw witness validation. Host oracle-coordinate control 8/8 (not a natural-language parser). One run per arm/task, arm order rotated. All logical memory invariants passed. No admission or changes to core/RC4.

| Arm | Correct / 8 | Empty final | Wrong nonempty | Calls | Input tokens | Output tokens | Total elapsed ms | Vocabulary calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| original | 2/8 | 6 | 0 | 18 | 8105 | 388 | 24768.395 | 0 |
| explicit | 7/8 | 0 | 1 | 18 | 10139 | 400 | 24605.737 | 0 |
| vocabulary | 8/8 | 0 | 0 | 21 | 14570 | 488 | 28302.853 | 3 |

| Objective | Original | Explicit | Vocabulary |
|---|---|---|---|
| identity | abstained | PASS | PASS |
| historical_property | abstained | FAIL wrong packet | PASS |
| relative_revision | PASS | PASS | PASS |
| compare | PASS | PASS | PASS |
| retired_identity | abstained | PASS | PASS |
| uncertain_property | abstained | PASS | PASS |
| other_domain | abstained | PASS | PASS |
| missing | abstained | PASS | PASS |

Live model gpt-6.1-terra; 57 calls, 32814 input + 1276 output = 34090 total tokens, usage complete. No monetary estimate. Original 2/8 again, but relative revision and comparison succeeded rather than retired identity (variation across runs). Explicit protocol 7/8, eliminated empty finals but selected a wrong unresolved packet for accented 'código' instead of stored 'codigo'. Vocabulary arm 8/8, no wrong nonempty selections in this fixture; it discovered 'codigo' through scoped admitted label tool then invoked property_at at correct cutoff. It also checked vocabulary in uncertain and missing tasks; these calls increased cost without changing their correct outcome. The explicit prompt clarification improved observed completion but is not a causal proof across models/tasks; one run per arm and same task templates reused. The vocabulary arm jointly adds prompt and tool, so their effects are not independently isolated. 100% on eight bounded tasks is not generalization or truth verification. Host oracle checks exact coordinates/status/value/aliases and witness IDs for supported/conflict packets; identity evidence remains host-typed. No novel procedure learning or semantic equivalence demonstrated.

Next: compile successful observable action traces into a small deterministic goal-procedure library with explicit host supervision, variable binding for entity/property/cutoff, runtime validation of relative revisions and vocabulary discovery. Evaluate on independently generated held-out entities, properties, revision sequences, paraphrases and adversarial ambiguity; compare replay with fresh LLM and simple deterministic language baseline, reject unsupported transfer. Do not learn failed actions or auto-admit facts. Preserve uncertainty, scope, evidence and independent scoring.
