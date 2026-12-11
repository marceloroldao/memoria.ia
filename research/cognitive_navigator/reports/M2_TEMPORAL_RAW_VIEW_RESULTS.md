# Reusable temporal raw view — measured results

Implementation 83151d44c6e028bcc9aefc76dcfc6045038a6772; native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48732212775 succeeded, two specific tests passed. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48732212732 native 97 passed, zero skipped, peak 87168 KiB (regression process, not isolated benchmark memory); structural 34 passed/1 skipped, MCN 74 passed/18 skipped without native binding. Original raw-witness benchmark reran successfully: https://github.com/marceloroldao/memoria.ia/actions/runs/48732212652. Suites overlap.

21/21 exact parity checks on same 17 constructed scenarios (witness IDs, quotes, raw checksums, provenance, conflict sets, status/reason, scope and audit counts; exclude timing fields only), 40 repeated warm runs across the four 10000-observation queries, 17 warm runs on smaller cases. No provider calls or automatic admission. Raw/journal invariants passed.

| Case | N | Cutoff | Baseline ms | Cold view ms | Median warm ms | Speedup |
|---|---:|---:|---:|---:|---:|---:|
| direct | 100 | 10 | 8.037 | 4.208 | 1.134 | 7.1x |
| other_property | 100 | 10 | 7.036 | 4.169 | 1.127 | 6.2x |
| alias_agreement | 100 | 10 | 7.010 | 3.985 | 1.190 | 5.9x |
| alias_conflict | 100 | 10 | 7.518 | 4.130 | 1.483 | 5.1x |
| untyped_conflict | 100 | 10 | 6.989 | 4.041 | 1.034 | 6.8x |
| untyped_other_property | 100 | 10 | 6.977 | 4.052 | 1.102 | 6.3x |
| wrong_value | 100 | 10 | 6.957 | 4.066 | 0.975 | 7.1x |
| wrong_lineage | 100 | 10 | 7.087 | 4.098 | 1.009 | 7.0x |
| wrong_property | 100 | 10 | 6.617 | 4.110 | 0.759 | 8.7x |
| wrong_entity | 100 | 10 | 6.673 | 4.064 | 0.768 | 8.7x |
| missing_observation | 100 | 10 | 6.913 | 4.055 | 0.997 | 6.9x |
| foreign_observation | 100 | 10 | 7.026 | 4.074 | 1.129 | 6.2x |
| foreign_untyped | 100 | 10 | 7.087 | 4.112 | 1.048 | 6.8x |
| question_witness | 100 | 10 | 7.055 | 4.208 | 1.161 | 6.1x |
| late_admission | 100 | 10 | 7.004 | 4.119 | 1.099 | 6.4x |
| late_admission | 100 | 20 | 6.924 | 4.119 | 1.190 | 5.8x |
| future_untyped | 10000 | 10 | 753.118 | 477.795 | 0.932 | 807.7x |
| future_untyped | 10000 | 20 | 748.136 | 477.795 | 0.926 | 808.0x |
| future_untyped | 10000 | 30 | 755.697 | 477.795 | 1.143 | 661.3x |
| future_untyped | 10000 | 10 | 746.312 | 477.795 | 0.889 | 839.7x |
| coverage_cap | 100 | 10 | 6.817 | 4.154 | 0.948 | 7.2x |

At N=10000, build once 477.795 ms; same-run baseline 746.312–755.697 ms, warm medians 0.889–1.143 ms, 661.3–839.7x. Ten warm repetitions each versus one baseline per query, descriptive microbenchmark on one constructed corpus. Cold build excluded from warm latency, but includes initial full raw read and index construction. Approximate first-query cost cold + warm: ~479 ms. No full text cached, only trajectory/postings metadata in RAM; relevant witnesses retrieved directly and verified by existing TextNavigator contract. No isolated memory-overhead measurement, no persistence of this index yet.

Dedicated tests confirm temporal filtering BEFORE candidate cap, exact scope isolation, append invalidation including backdated observations, explicit rebuild detects new relevant evidence, read/candidate caps. Freshness check compares raw count/last/durable sequence on same trusted store instance before and after query. Does not guarantee detection of external mutation/corruption outside checked witnesses, multi-process freshness, concurrency or atomic cross-journal snapshots. No change to default baseline behavior except preparation refactor; core/RC4 untouched. Still bounded 20k observations and controlled grammar. No semantic completeness or O(1) claim; temporal postings lookup is binary search plus bounded candidate examination; registry history work remains. Next: incremental verified append refresh, compare full rebuild parity, prove duplicate and backdated handling, then test persisted compact metadata and cold reopen, quantify actual RAM and storage overhead. Preserve fail-closed behavior on unverified change.
