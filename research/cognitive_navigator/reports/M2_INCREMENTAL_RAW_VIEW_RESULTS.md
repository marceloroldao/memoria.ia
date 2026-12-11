# Incremental temporal raw view — measured results

Implementation ef7f5c3e6a9c66c119cd6c1d72cf9afc5a387155; native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48732829826 succeeded, three specific tests passed. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48732829602 native 100 passed, zero skipped, 8.05 s, peak 87040 KiB (regression process, not isolated view overhead); structural 34 passed/1 skipped; MCN 74 passed/21 skipped without native binding. Suites overlap.

Three initial corpus sizes, nine successive suffix updates, all metadata equal to fresh full reconstruction, 36 paired query outputs equal excluding timing fields only. Duplicate exact append produces no new transaction or refresh; incomplete suffix blocks stale query and can be retried. New scopes, unaffected scope reuse, future and backdated records, candidate cutoff before cap verified. Registry journal indexes unchanged. No LLM calls or automatic admission. Raw corpus intentionally grows through host append, refresh does not write raw observations.

| Initial N | New observations | Final N | Full rebuild ms | Incremental ms | Gain | Raw envelopes read |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 101 | 14.128 | 0.410 | 34.5x | 1 |
| 100 | 10 | 111 | 11.176 | 1.305 | 8.6x | 10 |
| 100 | 100 | 211 | 13.114 | 6.869 | 1.9x | 100 |
| 1000 | 1 | 1001 | 71.354 | 0.679 | 105.0x | 1 |
| 1000 | 10 | 1011 | 61.869 | 1.544 | 40.1x | 10 |
| 1000 | 100 | 1111 | 69.145 | 10.989 | 6.3x | 100 |
| 10000 | 1 | 10001 | 624.013 | 5.566 | 112.1x | 1 |
| 10000 | 10 | 10011 | 617.352 | 9.307 | 66.3x | 10 |
| 10000 | 100 | 10111 | 634.296 | 16.597 | 38.2x | 100 |

At initial N=10000, cold construction 618.456 ms; suffix refresh 5.566/9.307/16.597 ms for 1/10/100 new observations, versus 624.013/617.352/634.296 ms rebuilds. These are single measured updates, exclude ingestion time and subsequent queries; no population estimate. Raw envelope reads count excludes prefix/final boundary ID lookups. All prior raw payloads remain in BDR; metadata remains in RAM. Exact historical cutoff is host-supplied event sequence, not immutable historical truth. A newly appended backdated observation changes the result for a previously queried cutoff, correctly reflecting the now-visible corpus. No claim of bitemporal semantics.

Limitations: affected scope map copies and merged postings/sequence arrays still incur O(N) metadata work in worst case; no O(1) claim. Prior prefix trust relies on same append-only store session, boundary ID and durable sequence checks, not full cryptographic proof against out-of-band modification. No concurrent access guarantee; private query sessions are not intended for reuse across refresh. Raw cap 20000, no persisted index, no isolated RAM measurement. No core/RC4 modifications.

Next: persist compact temporal metadata with exact canonical raw-prefix validation and cold reopen parity; quantify storage and isolated RAM overhead. Avoid claiming cheap verified cold reopen until authoritative prefix authentication is measured. Distinguish incremental append costs from persistence and startup costs.
