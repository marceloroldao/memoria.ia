# Compact raw observation journal — measured results

Implementation 96cc2b8007bb0cceeeba56037522b63e432f909d. Native BDR pinned v1.2.0 RC4. Run https://github.com/marceloroldao/memoria.ia/actions/runs/48718137697; six dedicated tests passed including abrupt process exit after 12 durable ACKs. Full native regression https://github.com/marceloroldao/memoria.ia/actions/runs/48718137594: 53 passed, no skips. Structural 34 passed/1 skipped; MCN 37 passed/11 skipped without native binding. Suites overlap.

Same 1000 canonical observations, 691150 payload bytes. Raw storage only, before trajectory checkpoint creation. All three methods preserved exact canonical envelope and trajectory snapshot SHA256 digests.

| Mode | Ingest ms | Cold reopen/read ms | Allocated file bytes |
|---|---:|---:|---:|
| Hierarchical reused | 3750.167 | 1162.420 | 179654656 |
| Native atomic plain | 455.613 | 35.340 | 958464 |
| Native atomic zlib | 448.728 | 39.997 | 712704 |

Against the reused hierarchical control, atomic zlib decreased allocated bytes by 99.6033%, or 252.07x smaller. Ingestion 8.36x faster; reopen/read 29.06x faster. Atomic plain achieves 187.44x smaller storage without compression. Thus eliminating byte-layer expansion is the dominant measured reduction; zlib provides a further 25.64% reduction versus atomic plain. Compressed representation including checksum is 478925 bytes, allocated raw store 712704 bytes. Both new variants confirmed durable_sequence=1000. Duplicate replay created no new transaction; conflicting provenance and corrupt frame rejected. Unchanged trajectory runtime consumes experimental logical API and cold reopens its native checkpoint. No provider calls.

Limitations: new physical format is not directly readable by original JSONL receipt reader; no production migration, concurrent writers, real power loss, mid-commit fault injection, full product/association footprint, or raw hierarchical node statistics parity. Process exit test after acknowledged writes is not power-loss simulation. Single synthetic sample per mode; timing advantage includes atomic co-location of indexes versus separate JSONL fsync, not solely compression. Native raw key-value data is still in BDR. Core and RC4 unchanged. Next: scale to 10k and beyond with bounded resource caps; compact derived trajectory checkpoints separately, introduce migration/read-only parity audit and fault injection; improve cognitive witness relevance before paid experiments.
