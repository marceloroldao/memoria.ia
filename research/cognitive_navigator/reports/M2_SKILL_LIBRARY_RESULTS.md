# Multi-skill library — measured results

Corrected implementation cac64d0896d7fa981aa0191b64d4dfd3f49f4304; native BDR v1.2.0 RC4. Run https://github.com/marceloroldao/memoria.ia/actions/runs/48723430194. Three dedicated unit tests passed; native regression run 48723430254: 70 passed, zero skipped. First run 48723303747 stopped due to missing domain argument in training harness; fixed without changing evaluation. Core 34 passed/1 skipped; MCN 52 passed/13 skipped without native binding. Suites overlap.

Library 4 families, 3068 serialized bytes (not allocated disk size), content-addressed native persistence and exact reopen, canonical duplicate/order invariance. One shared corpus 10008 observations. All new domain-specific families are supervised synthetic training; aliases host-approved, not inferred. No model calls.

| Domain | Query kind | Status | Operations | Elapsed ms | Gate |
|---|---|---|---:|---:|---|
| scale_indirect | canonical | citation_checked | 6 | 0.783 | PASS |
| scale_indirect | alias | citation_checked | 6 | 0.687 | PASS |
| scale_indirect | case_punctuation | citation_checked | 6 | 0.698 | PASS |
| bike | canonical | citation_checked | 6 | 0.565 | PASS |
| bike | alias | citation_checked | 6 | 0.567 | PASS |
| bike | case_punctuation | citation_checked | 6 | 0.556 | PASS |
| scope | canonical | citation_checked | 6 | 0.543 | PASS |
| scope | alias | citation_checked | 6 | 0.552 | PASS |
| scope | case_punctuation | citation_checked | 6 | 0.538 | PASS |
| color | canonical | citation_checked | 4 | 0.389 | PASS |
| color | alias | citation_checked | 4 | 0.398 | PASS |
| color | case_punctuation | citation_checked | 4 | 0.406 | PASS |
| negative | unknown | unresolved | 0 | 0.027 | PASS |
| negative | unapproved_paraphrase | unresolved | 0 | 0.022 | PASS |
| negative | ambiguous | unresolved | 0 | 0.023 | PASS |
| negative | negated_question | unresolved | 0 | 0.022 | PASS |

All positive cases exact answer, required citations and intended skill ID. Negative cases zero navigation calls. Logical memory unchanged: true. Timing excludes navigator construction, ingestion, index build and library reload. Same skill queried three ways on same corpus, not 12 independent problems. This is deterministic exact normalized signature routing with explicitly approved aliases, not semantic intent recognition or cross-domain transfer. Ambiguous alias is deliberately registered twice; unknown and unapproved formulations abstain. No claim of general language understanding or unrestricted learning. Next: evaluate reusable variable-role topology across domains with separately validated mappings, mixed known/unknown contradictions and held-out procedures. Core and RC4 unchanged.
