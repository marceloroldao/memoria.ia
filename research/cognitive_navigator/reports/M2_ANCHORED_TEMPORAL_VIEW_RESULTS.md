# Atomic raw commitment and authenticated temporal checkpoint — measured results

Implementation 4f4cd115c024e0920315eb3e5dc01a43262d9f9b, native BDR v1.2 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48761687091 succeeded; three tests passed. Structural regression 34 passed/1 skipped; MCN 74 passed/27 skipped without native binding. Native regression run 48761686882: 2026-12-11T10:14:22.0258200Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T10:14:55.6875182Z 106 passed in 10.72s
2026-12-11T10:14:55.7192460Z 	Maximum resident set size (kbytes): 87160. Suites overlap.

Three initial corpus sizes; 12 exact metadata comparisons and 36 paired query checks, equal excluding timing fields. Actual native close/reopen, suffix replay including backdated and foreign observations, duplicate idempotency, wrong key/forged anchor rejection, same-stamp same-boundary different-prefix rejection. Full chain audit detects provenance replacement. Process exit immediately after 12 durable acknowledgments, followed by reopen and chain verification, passed; not a power-loss test. Zero provider calls.

| Initial N | Suffix N | Fast ms | Full rebuild ms | Strict reopen ms | Raw envelope reads in fast path | Full chain audit ms |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0 | 1.460 | 3.060 | 3.716 | 0 | 2.767 |
| 100 | 1 | 1.741 | 3.142 | — | 2 | 2.831 |
| 100 | 11 | 2.271 | 3.275 | — | 22 | 3.072 |
| 100 | 111 | 7.867 | 6.008 | — | 222 | 5.592 |
| 1000 | 0 | 13.706 | 29.415 | 34.798 | 0 | 26.548 |
| 1000 | 1 | 19.173 | 30.067 | — | 2 | 26.467 |
| 1000 | 11 | 16.362 | 40.348 | — | 22 | 27.298 |
| 1000 | 111 | 22.619 | 36.573 | — | 222 | 29.740 |
| 10000 | 0 | 176.873 | 363.587 | 424.289 | 0 | 275.308 |
| 10000 | 1 | 192.133 | 400.218 | — | 2 | 282.413 |
| 10000 | 11 | 273.513 | 407.849 | — | 22 | 278.969 |
| 10000 | 111 | 239.228 | 416.435 | — | 222 | 302.995 |

| N | Plain ingest ms | Committed ingest ms | Plain raw file bytes | Committed raw file bytes | Strict seal ms |
|---:|---:|---:|---:|---:|---:|
| 100 | 31.456 | 31.762 | 62212 | 68418 | 8.620 |
| 1000 | 303.441 | 348.884 | 624483 | 686489 | 72.830 |
| 10000 | 2775.585 | 2671.850 | 6265289 | 6885295 | 859.175 |

At 10k and zero suffix, fast reopen 176.873 ms vs strict 424.289 ms (2.40x) and rebuild 363.587 ms (2.06x). Zero raw envelopes read; boundary ID lookup and native open excluded from envelope count. With 111 suffix, fast reopen 239.228 ms vs rebuild 416.435 ms (1.74x); suffix read twice (222 envelopes). At 100 initial and 111 suffix fast was slower than rebuild. At 10k raw file length overhead 620006 bytes (~9.9%, 62 bytes/observation); separate checkpoint file not included. One measurement per case, ingest timing noise includes native IO; do not claim faster ingest or precise hash cost from it. Seal 859.175 ms includes strict audit, checkpoint save, full chain audit, and signing. Initial full view creation and raw database open not included in seal or restoration timings. No OS cache flush or repeated latency distribution.

Security scope: trusted host HMAC key outside DB authenticates previously strictly audited checkpoint receipt and journal commitment. Fast path assumes native journal prefix remains immutable and writer is trusted. It does NOT authenticate all current raw payloads without rereading them: offline manipulation preserving head/stamp may evade fast restore; strict full chain audit remains necessary. No external monotonic rollback protection or key lifecycle demonstrated. No cross-process writers, power failure or hostile storage guarantee. Chain covers complete canonical envelopes including provenance, order and event content; query-level witness reads retain original verification. New separate format, no migration. Metadata decode still linear; raw cap 20k; no O(1) claim. Core/RC4 unchanged.

Next: remove double suffix read by passing verified immutable suffix to the existing refresh gate, then investigate a compact binary metadata encoding with exact decode parity, repeated timings, and safe checkpoint publication/rotation. Keep strict audit mode and explicitly trusted fast mode distinct.