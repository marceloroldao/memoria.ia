# R6 identity audit — measured results

Implementation ecb3a1c77f6be3d4c5b256f031da454281b2f43b; native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48726857187 succeeded, 16 tests passed (12 existing R6 tests and four new adapter tests). Native regression run 48726857086: 85 passed, zero skipped. Core 34 passed/1 skipped, MCN 67 passed/13 skipped without native binding. Suites overlap.

Ten constructed cases, three answerable and seven unsupported/unsafe under the external oracle. Same text corpus in both arms; R6 additionally receives typed host-admitted registry evidence, not a matched-information comparison. Registry canonical snapshots persisted and cold reopened in atomic native BDR. Previous and revised receipts preserved, not a production time journal. No LLM calls. Logical memory invariance verified.

| Arm | Correct hypotheses / 3 | Unsafe hypotheses / 7 | False abstentions / 3 | Appropriate abstentions / 7 |
|---|---:|---:|---:|---:|
| exact_only | 3/3 | 7/7 | 0/3 | 0/7 |
| r6 | 2/3 | 3/7 | 1/3 | 4/7 |

| Case | Core R6 state (direct pair) | Exact only | R6 audit |
|---|---|---|---|
| direct_conflict | supported (usable) | hypothesis (unsafe) | unresolved |
| direct_no_extra | supported (usable) | hypothesis | hypothesis |
| missing_identity | no pair | hypothesis (unsafe) | hypothesis (unsafe) |
| foreign_identity | no pair | hypothesis | hypothesis |
| single_lineage | no pair | hypothesis (unsafe) | hypothesis (unsafe) |
| candidate | candidate (blocked) | hypothesis (unsafe) | unresolved |
| revoked | contradicted (blocked) | hypothesis (unsafe) | unresolved |
| minority_divergence | supported (blocked) | hypothesis (unsafe) | unresolved |
| transitive_only | supported (usable) | hypothesis (unsafe) | hypothesis (unsafe) |
| benign_alias | supported (usable) | hypothesis | unresolved (false abstention) |

Unsafe proposals decreased 7 to 3 (57.1% relative reduction in this deliberately constructed suite). Direct conflict discovered at 10001 observations via direct alias expansion: 13 navigation operations vs 11 exact-only. R6 candidate with one convergence pair blocked; contradicted state blocked (6 supporting vs 10 divergent lineage pairs); minority divergence also blocked even though core state still supported (4 supporting, 2 divergent pairs). Old receipt still yields supported state. Foreign hierarchy does not leak. Same-lineage replay creates no R6 candidate, which is correctly not accepted as identity but leaves a known epistemic gap: the shadow hypothesis can still survive. Missing and transitive-only identity also remain unsafe under the oracle's hidden equivalence. No transitive closure or automatic identity admission. Benign extra property via alias causes false abstention. A successful audit does not establish truth, and the new registry assumes host-verified identity terminal keys, contexts and lineage independence. Registry adapter limits 64 records, 8 occurrences per label per context; not a scalable identity benchmark. No automatic fresh snapshot selection, temporal revocation history or property semantics; source independence asserted externally, not proven by distinct IDs. Core and RC4 unchanged. Next: preserve insufficient identity indications as uncertainty (without promoting to equivalence); evaluate explicit typed property distinction and revocation using actual R7 state journal, with independent controls and scope isolation.
