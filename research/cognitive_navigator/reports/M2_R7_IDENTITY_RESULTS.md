# R6 + R7 temporal identity registry — measured results

Implementation a3525b345b9f60018b71e545f3a8ad877165621e; actual native BDR RC4 and PersistentEvolvingAddressStateJournalV2. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48728001129 succeeded, 11 tests passed. Structural regression 34 passed/1 skipped; MCN 70 passed/14 skipped without binding. Native regression: 2026-12-11T06:24:33.4777650Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T06:25:13.7892498Z 89 passed in 6.53s
2026-12-11T06:25:13.8217492Z 	Maximum resident set size (kbytes): 87060. Suites overlap.

Five scoped registry revisions persisted and cold reopened, sequence 10/20/30/40/50; foreign sequence 999 isolated. Registry digest encoded as four unsigned 64-bit opaque addresses, exact scoped provenance IDs, predecessor chain verified. Fixed corpus 10001 observations includes a contradictory witness under an alias. No provider calls, no query-time admission, no memory changes.

| Check | Selected sequence | Outcome | Navigation operations | Time ms | Contract |
|---|---:|---|---:|---:|---|
| before_first | none | unresolved / identity_revision_unavailable | 0 | 0.051 | PASS |
| empty_initial | 10 | hypothesis / bounded_entity_audit_passed_not_truth | 11 | 2.120 | PASS |
| same_lineage | 20 | unresolved / identity_uncertain | 6 | 1.868 | PASS |
| supported | 30 | unresolved / unclassified_entity_occurrence | 13 | 2.090 | PASS |
| divergent | 40 | unresolved / identity_uncertain | 6 | 1.911 | PASS |
| current_retracted | 50 | hypothesis / bounded_entity_audit_passed_not_truth | 11 | 1.842 | PASS |
| historic_supported | 30 | unresolved / unclassified_entity_occurrence | 13 | 2.002 | PASS |
| historic_single | 20 | unresolved / identity_uncertain | 6 | 1.844 | PASS |
| foreign_anchor | none | unresolved / identity_revision_unavailable | 0 | 0.057 | PASS |
| unknown_anchor | none | unresolved / identity_revision_unavailable | 0 | 0.050 | PASS |

10/10 expected state-selection and behavior checks passed; this is NOT 10 correct answers. At sequence 20 the previous R6-only view returned a hypothesis despite same-lineage indications; the new conservative view preserves the indication as uncertainty without granting equivalence. Sequence 30 direct alias audit finds additional evidence and abstains; sequence 40 divergence blocks alias use. Explicit historical revision selection reproduces prior behavior after current registry was retracted. Unknown, foreign, and pre-first anchors abstain before navigation. Empty admitted registries at sequences 10 and 50 still yield hypotheses that are unsafe under the fixture's hidden identity oracle. No missing-identity solution. Retraction is host-published replacement snapshot, not proof of nonidentity; no automatic truth or validity inference. Historical selection refers ONLY to admission sequence of the identity registry; the text corpus remains fixed, not a historical world reconstruction. No multi-writer, power-loss or freshness across live processes demonstrated. Timing includes registry load and view construction but excludes corpus preparation and navigator construction. Core and RC4 unchanged.

Next: keep retracted/insufficient identity evidence as explicit uncertainty instead of forgetting it, with typed distinction between retraction and independently established nonidentity. Integrate scoped temporal property evidence and R8 only after verifying actual inference contracts, preserve separate hypotheses and admission.
