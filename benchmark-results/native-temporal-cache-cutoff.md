# Preparing the temporal cache up to the requested order

The temporal cache now records candidate positions in arrival order and extracts attributes up to the requested event order. Later queries can reuse parsed attributes and extend the cache when they need newer events. Turn text in the existing BDR remains authoritative. The cache keeps the original tie order when facts arrive out of sequence.

## Release benchmark

The baseline is `26ebb46581842b3834d05b44a62a553d9c76e68b`. Both builds used GCC 14.2.0 on Linux x86-64 (AMD EPYC 9V74) and Resolutive-DB `317882a00f041fc1568ff986af8016b09453f21a`. The [benchmark](../benchmarks/benchmark_native_temporal_recall.py) reopens the same BDR with each build and checks equality of the complete adapter responses. The medians use four first snapshots and 36 repeated queries per build and route. Opening the BDR, ingestion, HTTP, and Android are outside these measurements.

```sh
export PYTHONPATH=src
for sessions in 1 64; do
    python benchmarks/benchmark_native_temporal_recall.py \
        --baseline /path/to/baseline.so --candidate /path/to/candidate.so \
        --sizes 2048 8192 --sessions "$sessions" --snapshot-order 25
done
python benchmarks/benchmark_native_temporal_recall.py \
    --baseline /path/to/baseline.so --candidate /path/to/candidate.so \
    --sizes 8192 --snapshot-order 70
```

| Records | Sessions | Snapshot cutoff | First snapshot (ms) | Repeated snapshot (ms) | Repeated comparison (ms) | Repeated timeline (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,048 | 1 | 25 | 2.303 → 0.996 | 0.094 → 0.093 | 0.161 → 0.161 | 0.197 → 0.202 |
| 8,192 | 1 | 25 | 8.981 → 3.723 | 0.350 → 0.328 | 0.554 → 0.546 | 0.694 → 0.676 |
| 2,048 | 64 | 25 | 0.174 → 0.184 | 0.032 → 0.032 | 0.043 → 0.042 | 0.051 → 0.050 |
| 8,192 | 64 | 25 | 0.564 → 0.459 | 0.097 → 0.098 | 0.055 → 0.054 | 0.060 → 0.060 |
| 8,192 | 1 | 70 | 9.404 → 9.387 | 0.729 → 0.712 | 0.554 → 0.552 | 0.690 → 0.680 |

The first-query gain depends on how much of the requested session falls after the cutoff. Order 70 includes the entire synthetic history. On the tested 64-bit build the candidate position takes 16 bytes. For a fully parsed cache of 8,192 records with one attribute per record, the arrays occupy about 64 KiB more than the baseline. This estimate excludes allocator overhead and temporary query state.

## Validation

All 39 native tests and all 23 selected integration tests passed. The integration tests include 426 queries checked against an independent reference and a regression case covering reopen, widening the cutoff, ties, and a later arrival with an earlier event order.
