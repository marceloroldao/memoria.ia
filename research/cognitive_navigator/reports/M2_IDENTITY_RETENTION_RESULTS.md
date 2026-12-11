# Retained uncertainty — measured results

Implementation 30bed7651255301c14d8faea9d6759b919e9c247; actual R7 journal, native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48728700192 succeeded, three dedicated tests passed. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48728700157: native 92 passed, zero skipped; structural 34 passed/1 skipped; MCN 72 passed/15 skipped without native binding. Suites overlap.

Same fixed 10001-observation corpus in both arms, seven scoped host-admitted registry revisions, foreign revision isolated. Cold reopen before queries. All 12 behavior checks and additional history-cap check passed; this is not 13 correct answers. Zero provider calls, no automatic admission, all logical state unchanged.

| Check | Sequence | Previous status | Retained status | Previous ms | Retained ms |
|---|---:|---|---|---:|---:|
| before_first | none | unresolved | unresolved | 0.062 | 0.074 |
| initial_unknown | 10 | hypothesis | hypothesis | 2.253 | 1.987 |
| single_lineage | 20 | unresolved | unresolved | 1.998 | 2.102 |
| supported | 30 | unresolved | unresolved | 2.281 | 2.579 |
| divergent | 40 | unresolved | unresolved | 2.087 | 2.710 |
| withdrawn | 50 | hypothesis | unresolved | 1.982 | 2.789 |
| readmitted | 60 | unresolved | unresolved | 2.273 | 3.257 |
| partial_withdrawal | 70 | hypothesis | unresolved | 2.039 | 3.183 |
| historic_unknown | 10 | hypothesis | hypothesis | 2.027 | 2.022 |
| historic_withdrawn | 50 | hypothesis | unresolved | 2.007 | 2.781 |
| foreign_anchor | none | unresolved | unresolved | 0.055 | 0.049 |
| unknown_anchor | none | unresolved | unresolved | 0.046 | 0.060 |

Three query instances that previously returned an unsafe hypothesis after full/partial withdrawal now abstain, including a repeat query at the historical withdrawal revision (two distinct withdrawn states). Historical initial unknown continues to return the unsafe hypothesis in two repeated query instances; no future information leakage, but no solution to missing evidence. Current explicitly readmitted R6 support restores direct alias use, not truth verification; contradictory text still causes abstention. Retired indication retains last observed revision and its supporting/contradicting evidence IDs. No equivalence by transitivity or negative identity inference. Cap blocks before navigation (registry access still occurs). Time includes rebuilding registry history prefix and does not include text preparation/navigator construction. One run, small fixed registry, not a scalability claim. Full prefix reconstruction is bounded at 32 revisions; history compaction/indexing still untested. Historical validity only concerns admitted registry, text held fixed. Host can publish new snapshots; no autonomous retraction/admission or proof of independence. Core/RC4 untouched.

Next: typed property evidence scoped by entity/property/admission sequence, with explicit distinction between unrelated properties and competing values, then audit actual R8 contracts and use them where applicable. Do not infer nonidentity from withdrawal or treat missing evidence as truth.
