# Persistent postings — measured results

Implementation ccb7f34ff4cf7fb82bbca059b845e50de82f435a; run https://github.com/marceloroldao/memoria.ia/actions/runs/48716799026.
Four persistence gates passed (SQLite and native BDR reopen, stale snapshot, idempotence, scope, malformed receipt and incomplete memberships). All 108 timed query pairs matched original core outputs. No provider calls.

| N | RAM build ms | Persistent build ms | Reopen ms | Serialized bytes | Disk file bytes | Rare reopened median us |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0.228 | 18.728 | 7.833 | 4033 | 1108597 | 25.729 |
| 1000 | 1.537 | 169.773 | 51.410 | 41808 | 11367424 | 16.615 |
| 10000 | 14.684 | 1854.557 | 579.276 | 449647 | 121240212 | 16.295 |

Native BDR RC4 pinned. Reopened index is usable and exact; persistent snapshot is not a performance improvement for cold setup: at N=10000, ~579 ms reopen vs ~14.7 ms RAM build. About 121.2 MB of files for 449.6 kB serialized postings (~270x); file sizes not allocated blocks. This is a synthetic prebuilt trajectory corpus, not full raw memory ingestion. Query remains RAM-resident; no BDR on-demand lookup or universal O(1) demonstration. No automatic integration; keep RAM index as preferred experimental path until persistence is improved.

Source audit of raw observation ingestion: StructuralObservationPersistence.store calls _open, reconstruct, add, close for each envelope; StructuralObservationStore.append also fsyncs index row. BDRResolutiveMemory.add submits individual atomic sequence through add_resolutive_memory and uses native hierarchical representation, not a simple raw blob store. These are confirmed code paths, but causal contribution to storage/time inflation not yet isolated. Next: bounded no-LLM benchmark separating open/close, add, and fsync, compare long-lived BDR handle with same logical records and durability; test raw compact storage alternatives only with identical identities, replay and failure checks. Do not modify core yet. Separately improve evidence relevance and abstention before further paid scale experiments.

Core regression 34 passed/1 skipped; MCN 35 passed/5 skipped. Full native regression: Native full regression still in progress at report time.
Prior scale run cancelled with 100 and 1000 observations only; results separately archived. Core and RC4 unchanged.
