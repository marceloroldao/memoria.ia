# Strict persisted temporal view — measured results

Implementation f5fc7e632c369cb19ea3af4a9802211df5786702, native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48733541451 succeeded; three specific unit tests passed. Structural regression 34 passed/1 skipped; MCN 74 passed/24 skipped without binding. Native regression run 48733541290: 2026-12-11T07:06:20.2412208Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T07:06:54.5566506Z 103 passed in 6.52s
2026-12-11T07:06:54.5898506Z 	Maximum resident set size (kbytes): 87332. Suites overlap.

Three corpus sizes, actual native raw close/reopen, exact restored index parity in all three, 12 paired query checks equal excluding timings. Empty snapshot, forged missing posting, same-stamp different corpus and stale checkpoint rejected as specified (empty snapshot accepted and reopened). Incremental refresh after reopen and new checkpoint verified; duplicate save returns same receipt. Zero provider calls. Host appends one backdated observation per corpus; queries and checkpoint restoration do not change raw data.

| N | Rebuild ms | Save ms | Reopen ms | Decode ms | Raw verification ms | Raw envelopes read |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 4.162 | 2.165 | 5.039 | 1.878 | 3.133 | 100 |
| 1000 | 42.680 | 15.459 | 54.599 | 22.101 | 32.003 | 1000 |
| 10000 | 455.770 | 168.384 | 519.061 | 200.296 | 314.031 | 10000 |

| N | Serialized bytes | Initial BDR index file bytes | Two snapshots file bytes | Retained traced Python bytes | Peak traced Python bytes |
|---:|---:|---:|---:|---:|---:|
| 100 | 27688 | 10006 | 20056 | 125765 | 277767 |
| 1000 | 277552 | 110691 | 221427 | 1119486 | 2261556 |
| 10000 | 2820986 | 1095245 | 2190541 | 11050739 | 22793272 |

At N=10000, strict reopen 519.061 ms vs full rebuild 455.770 ms: ~13.9% SLOWER, not startup acceleration. Reopening persisted postings avoids regenerating memberships but authenticates every raw envelope; verification takes 314.031 ms and decoding/validation 200.296 ms. The checkpoint provides durable recoverability and exact membership validation, not speed under this strict policy. Warm query 0.405–0.855 ms for four cutoffs (one unavailable revision, one hypothesis, two abstentions). Single-run descriptive timings; OS cache not flushed. Native index files 1.095 MB (109.5 bytes/initial observation), two snapshots 2.191 MB. File lengths, not filesystem allocation. Python tracemalloc retained 11.051 MB and peak 22.793 MB in separately traced reopen, excludes native allocations and preexisting objects; not process RSS. Serialized payload 2.821 MB. No full raw texts retained.

Limitations: explicit receipt selection; no automatic pointer/GC, no authenticated external trust anchor, no external writer/concurrent access guarantee. Strict verification linear and raw cap 20k. No general temporal semantics, no O(1) claim. Core/RC4 untouched. Next: evaluate append-only raw journal commitment bound atomically to each native transaction, authenticated checkpoint binding and stale suffix replay, compare strict audit vs explicitly trusted fast path. Do not treat checksum of derived metadata alone or count/sequence as proof of raw completeness; retain strict verification as independent reference. Quantify storage/ingest overhead, corruption detection limits and crash semantics before claiming faster startup.
