# M4.2 native scale results and M4.3 compact evidence protocol

M4.2 native CI run 48874431476: all three scale jobs passed, structural run 48874431217 passed. Logs measured (decimal MB, seconds): 

| events | disk bytes | write seconds | writer RSS bytes | open+replay seconds | audit seconds | reader peak RSS bytes |
|---:|---:|---:|---:|---:|---:|---:|
|10000|1947054|0.372595879|27803648|0.022952493|0.259527957|29192192|
|100000|19856331|5.231416888|55570432|0.125593985|4.046069792|74747904|
|1000000|200793108|37.519644697|335556608|0.764421444|27.757245615|534396928|

Job IDs 150299267606, 150299268043, 150299268077 respectively. 64 events per durable batch; BDR v1.2.0-rc4 pinned. All full audits and state/chain checks passed. At 1m: 200.793 bytes/event, 26652.7 events/s, P95 batch latency 2.501 ms, tail replay zero events. Reader peak includes full audit, not isolated recovery RSS. Fresh subprocess with OS cache not dropped, distinct runners, one trial per scale, synthetic feedback and fixed learner; not a mobile or RAG comparison. No claim of constant total recovery time.

M4.3 implementation ff5796dfc6a9a35be67b9ba19a7d3fa49b48a01f, benchmark 3309a7e8af65659ff5b9bd7649c423d9822f7e8e, workflow 7494ba8284756b28392e0d1337e999f082e0ae26. Replace per-event BDR records with one block per 64 events, each event encoded as uint64 time plus uint16 label and five ternary sensors. Block header 46 bytes and SHA-256 trailer 32 bytes. Full block payload 718 bytes (11.21875 bytes/event excluding BDR, checkpoint and metadata overhead). Existing canonical event hash chain unchanged. Format marker; new database only; checkpoints, genesis evidence and head retained; partial block can be extended after reopen. Atomic synchronous transaction updates block, checkpoint if necessary and head. Proposed tests: all 486 combinations of five ternary sensors and binary label, corruption/truncation/index mismatch rejection, partial tail reopen/extension, paired fresh-process reference and compact format at 10k/100k/1m, exact state and chain equality, full audits. Comparison is paired by deterministic fixture and runner, but not randomized order/repeated trials; compact audit additionally verifies intermediate checkpoints. No native mid-transaction crash injection, migration, mobile test or measured M4.3 savings yet at report creation. Zero provider calls; core and RC4 unchanged.
