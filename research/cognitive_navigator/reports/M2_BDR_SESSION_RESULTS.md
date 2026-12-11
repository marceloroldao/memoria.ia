# BDR ingestion session — measured results

Implementation 151a06f5391008dd99018870efec592c83f61bda; native BDR pinned v1.2 RC4, run https://github.com/marceloroldao/memoria.ia/actions/runs/48717607946. Both dedicated invariants passed. Selected native regression run 48717607901: 47 passed/0 skipped; structural 34 passed/1 skipped, MCN 35 passed/7 skipped. Suites overlap.

| N | Per-record ms | Reused ms | Speedup | Allocated original bytes | Allocated reused bytes |
|---:|---:|---:|---:|---:|---:|
| 30 | 304.409 | 47.188 | 6.45 | 5394432 | 5394432 |
| 100 | 2913.340 | 195.491 | 14.90 | 17997824 | 17993728 |
| 200 | 12067.476 | 367.143 | 32.87 | 36007936 | 36003840 |

At 200, native handle open/close combined 94.03% of original wall time, 9558.637 ms open + 1787.959 ms close. Reuse reduces 200 open/close cycles to one; preserves 200 durable adds and 200 Python index fsyncs. All three pairs have identical canonical envelope, index and trajectory digests. Standard production reader reopened successfully; duplicate replay unchanged. No provider calls.

Storage amplification remains: for 200 records, 137793 serialized envelope bytes, 36003840 allocated file bytes (261.29x). Reuse is a time optimization, not a storage solution. Native internal sync timing not isolated, no crash/power-loss or concurrent-writer test. No association sync, one paired sample per size, no extrapolated 1000/10000 claim. Adapter research-only, no core/RC4 change.

Next: bounded 1000-record reuse trial and comparison of BDR's hierarchical storage path against a compact lossless raw-envelope representation using exact digests and recovery semantics; do not weaken durability. Profile storage separately and keep old format until migration and crash gates. Cognitive relevance and abstention still unresolved.
