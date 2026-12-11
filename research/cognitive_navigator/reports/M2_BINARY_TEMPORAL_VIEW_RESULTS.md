# Binary temporal metadata and single verified suffix replay — measured results

Implementation 4301409453787b2d21eb73854105d96adb00f27e; CI-only fix e9643a6443c60ce6c5b1674fdefb8c27aa334c9c. Initial dedicated run 48762492673 failed before tests because two paths were missing the research directory prefix; corrected without changing implementation or criteria. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48762685677 succeeded, 8 tests passed (2 new and 6 existing). Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48762685659 native 108 passed, 10.82 s, peak RSS 87412 KiB for regression process; structural 34 passed/1 skipped, MCN 74 passed/29 skipped without native binding. Suites overlap.

Three corpora, four suffix sizes each, three methods, five repeats each: 180 exact restored-index comparisons and 540 paired query checks equal to full reconstruction excluding timing fields. These are repeated checks, not independent natural-language tasks. Independent strict binary restore for each corpus and full chain audit after each batch passed. Zero provider calls. Native raw sequence unchanged by reads. No core/RC4 changes.

| Initial N | Suffix N | JSON double ms | JSON single ms | Binary single ms | Full rebuild ms (single measurement) | Raw reads double/single |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0 | 2.410 | 2.395 | 2.469 | 5.880 | 0/0 |
| 100 | 1 | 2.707 | 2.678 | 2.685 | 6.117 | 2/1 |
| 100 | 11 | 3.866 | 3.364 | 3.403 | 6.411 | 22/11 |
| 100 | 111 | 14.426 | 10.004 | 9.988 | 12.647 | 222/111 |
| 1000 | 0 | 23.006 | 22.831 | 23.174 | 58.510 | 0/0 |
| 1000 | 1 | 24.570 | 24.453 | 24.617 | 60.274 | 2/1 |
| 1000 | 11 | 26.091 | 25.181 | 25.344 | 60.640 | 22/11 |
| 1000 | 111 | 36.931 | 32.489 | 32.488 | 64.689 | 222/111 |
| 10000 | 0 | 294.255 | 299.102 | 257.309 | 619.431 | 0/0 |
| 10000 | 1 | 311.938 | 312.417 | 264.924 | 649.716 | 2/1 |
| 10000 | 11 | 323.299 | 314.711 | 272.761 | 690.643 | 22/11 |
| 10000 | 111 | 330.738 | 325.131 | 284.796 | 687.021 | 222/111 |

| N | JSON serialized bytes | Binary serialized bytes | JSON BDR file bytes | Binary BDR file bytes | JSON seal ms | Binary seal ms |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 27508 | 13637 | 9997 | 8090 | 15.273 | 14.376 |
| 1000 | 277374 | 136036 | 110593 | 87280 | 143.978 | 136.298 |
| 10000 | 2820818 | 1369035 | 1095093 | 900005 | 1474.947 | 1414.401 |

At 10k, binary serialized payload reduced 51.47%, compressed BDR checkpoint file lengths reduced 17.81% (900005 vs 1095093 bytes; ~90 bytes per observation, excludes raw journal). Zero-suffix median binary 257.309 ms vs JSON double 294.255 ms (12.56% less time) and full rebuild 619.431 ms (2.41x, different measurement repetitions). Suffix 111 median binary 284.796 ms vs JSON double 330.738 ms; raw reads 111 vs 222. Isolated JSON single suffix median 17.220 ms vs JSON double suffix 23.378 ms at N=10000, suffix 111. Small corpora do not show consistent binary speedup, although size decreases. Binary strict reopen at 10k 703.046 ms remains slower than full rebuild. No cross-run latency comparison; OS cache not flushed, native open excluded, five within-session repetitions, full rebuild and strict controls single measurement. No isolated RAM claim. HMAC trust and immutable audited prefix assumptions unchanged. Binary format rejects truncation/trailing bytes/wrong magic; same canonical ID and membership validation as JSON, no arbitrary supplied suffix. No power loss, hostile storage, rollback protection, concurrency, migration or GC demonstrated.

Next: trusted atomic checkpoint publication/rotation and bounded retention, explicit rollback/fallback policy with external monotonic anchor if needed, process interruption tests at publication boundaries. Preserve strict audit and trusted fast paths separately; measure storage across many updates. No automatic deletion of existing user data.
