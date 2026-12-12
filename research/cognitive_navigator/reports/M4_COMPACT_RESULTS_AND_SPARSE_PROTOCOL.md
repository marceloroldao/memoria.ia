# M4.3 compact results and M4.4 sparse checkpoint protocol

M4.3 native run 48900982483 all three jobs passed; structural gate 48900982346 passed. Source: job logs 150391645489 / 150391645804 / 150391646056. Both formats identical canonical state and evidence chain at every scale, full audits passed, all 486 codec cases and partial resume passed.

| events | reference disk bytes | compact disk bytes | reference writer RSS | compact writer RSS | reference reader peak RSS | compact reader peak RSS |
|---:|---:|---:|---:|---:|---:|---:|
|10000|1947054|318789|27652096|25133056|29233152|25133056|
|100000|19856331|3372320|55382016|27942912|74588160|30904320|
|1000000|200793108|33972922|335273984|59465728|534044672|92508160|

At 1m: disk reduction 83.0806%, writer peak reduction 82.2635%, reader peak reduction 82.6778%; recovery .629006871 -> .111313345 s; throughput 31140.04 -> 41283.21 events/s; p95 batch latency .002065727 -> .001556458 s; full audit 21.84586 -> 19.19293 s. Reader peak includes audit. Linux single trial per scale, OS cache not cleared, synthetic five ternary sensors and binary label, not general-purpose text compression, no Android validation. No native inside-batch fault injection.

M4.4 implementation 2b8653615dccee513b5dee800b3539434930b71e, benchmark fabca76766ca557caa8f69b35c4e6c314e13bd1b. New isolated format retains 64-event blocks, synchronous batches and unchanged canonical evidence chain; checkpoint cadence becomes 1024 events. At 1m, periodic checkpoint count excluding genesis falls from 15625 to 976, tail replay increases from 0 to 576. Maximum tail replay 1023 vs 63, no bound on wall time. Test partial resume and exact 1023/0/1 replay around checkpoint boundary, paired M4.3 vs M4.4 at 10k/100k/1m, compare canonical state and chain, complete audits and performance. No measured M4.4 results yet. Fresh format only; no migration, no production/core changes or LLM calls. Less checkpoint overhead may trade off against restart latency; do not promote until measured.