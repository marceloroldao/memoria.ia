# Shared observation storage in the external episode journal

The experimental BDR adapter stores a canonical observation body once by
SHA-256. It keeps the source, logical tick and original envelope digest
in each episode's own record. The first occurrence writes the shared body and
the episode metadata in the same durable transaction as the indexes. Every
reopen verifies the shared body, reconstructs the canonical source bytes,
checks their digest and rebuilds the same EvidenceCore. The adapter has its
own format marker and is available to the benchmark.

## Disk usage

Three runs per workload on the same x86-64 host with Python 3.12.16,
SQLite 3.53.1 and native BDR v1.2.0-rc4 at
`317882a00f041fc1568ff986af8016b09453f21a`. Each workload sent the same
10,000 synthetic episodes to all stores. Bodies differ by region in the mixed
and unique workloads. Every record has its own identity and logical tick.
Bytes are the sum of file lengths. The ingest peak includes journal files.
File sizes were identical across the three runs.

| Workload | Distinct bodies | SQLite after close | BDR after close | Shared BDR after close | Reduction vs BDR | Shared BDR bytes/episode |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeated | 1 | 12,427,264 | 10,144,525 | 5,754,853 | 43.27% | 575.49 |
| Mixed | 1,016 | 12,427,264 | 10,133,789 | 6,094,681 | 39.86% | 609.47 |
| Unique | 10,000 | 12,427,264 | 10,183,415 | 9,103,412 | 10.61% | 910.34 |

The unique workload benefits from the compact envelope representation, which
reconstructs fields already known from the schema or identity index. SQLite
peaked at 16,436,872 bytes for each workload. The closed and peak sizes were
the same for both BDR formats in this run.

The RAG storage control used 41,873,408 bytes after close and peaked at
45,145,712 bytes for each workload. It used one canonical source chunk and
one 384-dimensional float32 lexical hashing vector per episode in SQLite,
with exact vector search. Its storage depends on the chosen representation,
chunking and backend. Its reopen just opens the database and search scans
its vectors. Memoria.ia reopen verifies the source and rebuilds the graph.

## Timing and parity

All times are medians of three runs, in seconds. Ingest time sums elapsed time
in the write calls. The query suite reads history, current and historical
state, the conflict view and one source-backed inference path. Its timing is
for the whole suite.

| Workload | SQLite ingest | BDR ingest | Shared BDR ingest | SQLite reopen | BDR reopen | Shared BDR reopen | Shared BDR query suite |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeated | 0.372 | 0.436 | 0.653 | 0.203 | 0.306 | 0.408 | 0.258 |
| Mixed | 0.383 | 0.540 | 0.617 | 0.302 | 0.303 | 0.411 | 0.171 |
| Unique | 0.369 | 0.426 | 0.699 | 0.210 | 0.301 | 0.534 | 0.161 |

All runs passed exact source hash, graph, temporal, provenance and inference
parity before and after reopen. Exact retries added zero records. A changed
observation under an existing identity was rejected. The external episode
schema produces the `observed_experience` predicate, so this workload exercises
rejection of conflicting retries and parity of the conflict view. Native
tests also covered torn writes with a new shared body, damaged metadata,
damaged shared bodies, and repeated identities in the sequence index.
The targeted suite passed 30 tests.

These results cover synthetic external episodes. The size of a deployed
Memoria.ia instance and the cost of replaying larger real journals remain
unmeasured. The experiment ran in temporary directories.

## Reproduce

From a Memoria.ia checkout with the pinned BDR source in a sibling directory,
build its `bdr_atomic_c_api_shared` CMake target in Release mode and make
the Memoria.ia product and test dependencies available.

```bash
test "$(git -C ../resolutive-DB rev-parse HEAD)" = 317882a00f041fc1568ff986af8016b09453f21a
cmake -S ../resolutive-DB -B ../bdr-build -DCMAKE_BUILD_TYPE=Release
cmake --build ../bdr-build --target bdr_atomic_c_api_shared
export PYTHONPATH="src:../resolutive-DB"
export BDR_ATOMIC_LIBRARY="$(realpath ../bdr-build/experimental/api_v86/libbdr_atomic_c_api.so)"
python -m pytest -q tests/test_external_episode_bdr_candidate.py \
    tests/test_external_episode_bdr_online_mirror.py \
    tests/test_external_episode_incremental.py tests/test_external_observed_episodes.py
python scripts/benchmark_external_episode_storage.py --bdr-library "$BDR_ATOMIC_LIBRARY" \
    --scale 10000 --rag-dimensions 384
```
