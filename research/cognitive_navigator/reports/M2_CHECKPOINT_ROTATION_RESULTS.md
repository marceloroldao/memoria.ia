# Atomic checkpoint rotation — measured results

Implementation 413a5e343333d0c64fe480ed9ed6ea653adaec61; native BDR v1.2.0 RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48763453848 succeeded; three tests passed. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48763453691 native 111 passed in 11.00 s, peak 87456 KiB for regression process; structural 34 passed/1 skipped, MCN 74 passed/32 skipped without native binding. Suites overlap.

Three initial corpus sizes, six generations each (+10 observations per subsequent generation), 18 current and 15 previous checkpoint recoveries exactly equal to full reconstructed metadata. Current reads zero raw envelopes, previous reads 10 and reaches live raw head. Duplicate publication unchanged; native raw count, commitment and sequence preserved by rotation. Full chain audit passed. Three unit tests include process exit before and after atomic manifest publication, missing current payload with explicit previous recovery, externally supplied floor detecting signed older manifest, unowned directory untouched. No automatic fallback, no provider calls.

| Initial N | Generation | Current N | Retained | Rotation file bytes | Unbounded file bytes | Publish ms | Recover ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 100 | 1 | 9254 | 8090 | 13.297 | 2.136 |
| 100 | 2 | 110 | 2 | 18827 | 16784 | 49.316 | 2.337 |
| 100 | 3 | 120 | 2 | 20158 | 26136 | 17.660 | 2.505 |
| 100 | 4 | 130 | 2 | 21470 | 36142 | 18.643 | 2.508 |
| 100 | 5 | 140 | 2 | 22779 | 46803 | 19.139 | 2.605 |
| 100 | 6 | 150 | 2 | 24081 | 58111 | 20.523 | 2.807 |
| 1000 | 1 | 1000 | 1 | 88447 | 87280 | 96.300 | 17.916 |
| 1000 | 2 | 1010 | 2 | 177233 | 175184 | 117.918 | 18.781 |
| 1000 | 3 | 1020 | 2 | 178657 | 263819 | 119.407 | 19.147 |
| 1000 | 4 | 1030 | 2 | 180111 | 353177 | 120.611 | 19.624 |
| 1000 | 5 | 1040 | 2 | 181559 | 443260 | 143.144 | 19.852 |
| 1000 | 6 | 1050 | 2 | 182948 | 534007 | 135.803 | 20.380 |
| 10000 | 1 | 10000 | 1 | 901175 | 900005 | 1029.118 | 203.943 |
| 10000 | 2 | 10010 | 2 | 1802916 | 1800861 | 1217.821 | 229.465 |
| 10000 | 3 | 10020 | 2 | 1804709 | 2702590 | 1335.209 | 232.740 |
| 10000 | 4 | 10030 | 2 | 1806247 | 3604984 | 1306.981 | 242.075 |
| 10000 | 5 | 10040 | 2 | 1807472 | 4507938 | 1318.102 | 225.914 |
| 10000 | 6 | 10050 | 2 | 1808957 | 5411817 | 1300.238 | 228.755 |

At initial N=10000, generation six (10050 observations), retained derived storage 1808957 bytes vs 5411817 bytes, 66.57% reduction, includes signed manifests/ownership metadata, excludes raw. 2 generations retained after pruning, not a fixed byte cap as corpus grows. Peak during publication can include third generation; interruption can leave staged or partially pruned directories. Unowned directories are not removed. Publish ~1.03–1.34 s at 10k, includes strict seal, previous verification, filesystem sync and pruning; current restore ~204–242 ms, excludes native raw open. Single timings, no cache flush, not a physical allocated-block or RAM measurement. Baseline unbounded retains six snapshots; no speed comparison for publication.

Trust boundary: local POSIX filesystem, single trusted writer, dedicated root, HMAC key external, explicit trusted external floor required to detect signed manifest rollback below generation or same-generation digest mismatch. No external monotonic service implemented, no protection against raw suffix rollback beyond last checkpoint, no hostile filesystem/concurrent access/power-loss guarantee. Process exit tests occur at explicit boundaries, not during fsync or arbitrary BDR writes. Recovery from missing current checkpoint is explicit; publishing after current corruption requires separate repair policy not implemented. No automatic deletion outside owned derived checkpoint directories, no production migration, core/RC4 unchanged. Next: return to cognitive navigator research with goal-directed R6/R7/R8 tool selection on real LLM vs deterministic procedures, including novel task control, failure/abstention and provider cost. Infrastructure can later be hardened with explicit repair protocol and larger-scale performance benchmark without delaying cognitive evaluation.
