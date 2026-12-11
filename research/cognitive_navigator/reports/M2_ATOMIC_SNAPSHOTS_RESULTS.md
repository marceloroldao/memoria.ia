# Atomic compact snapshots — measured results

Successful corrected implementation 03482011fa6c8a369924b1b4edc056a8862b1e2a; native BDR pinned v1.2.0 RC4. Run https://github.com/marceloroldao/memoria.ia/actions/runs/48718952271. Three dedicated tests passed. First run 48718772431 failed due to comparing insertion order with canonical ordinal order in posting lists; corrected only harness comparison to sorted membership, maintaining exact row and lookup output checks. No production code modified.

| N | Raw allocated bytes | Trajectory allocated bytes | Postings allocated bytes | Total allocated bytes |
|---:|---:|---:|---:|---:|
| 1000 | 716800 | 90112 | 40960 | 847872 |
| 10000 | 7135232 | 856064 | 405504 | 8396800 |

| N | Raw ingest ms | Raw reopen/read ms | Trajectory build ms | Trajectory reopen ms | Postings build ms | Postings reopen ms |
|---:|---:|---:|---:|---:|---:|---:|
| 1000 | 349.980 | 44.491 | 56.616 | 15.041 | 14.646 | 9.743 |
| 10000 | 3066.982 | 360.887 | 583.135 | 193.513 | 220.767 | 132.412 |

Matched 1000-record comparison uses identical compact raw journal on both sides. Legacy derived trajectory 113139712 bytes, legacy derived postings 23252992 bytes, combined with raw 137109504 bytes versus 847872 compact total (161.710x smaller; 99.3816% reduction). At 10000 no legacy comparison was run; total measured 8396800 bytes (~839.68 allocated bytes per observation for these three components). Build times exclude reference verification and other overhead; sum of three stage durations is not end-to-end latency. All cases passed exact reference occurrence parity, cold snapshot byte equality, canonical posting membership equality and five sample query parity checks per size. Native raw durable sequences verified; suffix replay unit tested. No provider calls.

Limitations: separate research format, no production migration, concurrent writers, power loss or atomic pointer-failure injection. Old snapshots retained; repeated checkpoint growth and GC not measured. No association runtime, R7 state journal, product API, or LLM included; not total product footprint. Reopening still materializes and validates entire snapshot. No claim of universal O(1) or general answer accuracy. 10k compact-only measurement not a matched legacy reduction. Core and RC4 unchanged.

Native regression: 2026-12-11T05:12:59.1216096Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T05:13:36.1748459Z 56 passed in 10.26s
2026-12-11T05:13:36.2087573Z 	Maximum resident set size (kbytes): 86292
Structural 34 passed/1 skipped; MCN 38 passed/13 skipped without native binding. Overlapping suites.

Next: bounded incremental checkpoint/retention experiments and migration audit; prioritize fixing witness relevance and abstention on the recorded 100/1000 failures, then repeat matched cognitive scale tests using compact native BDR.
