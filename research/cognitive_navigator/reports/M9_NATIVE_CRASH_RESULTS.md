# M9.1 — Native BDR abrupt recovery results

Verified [CI 48997090189](https://github.com/marceloroldao/memoria.ia/actions/runs/48997090189), job 150704762875, isolated structural gate 48997090088 passed. Head 8dc7be8096374c054a9e838541673f68969d2f59. Actual pinned BDR RC4, ABI 2.

24 trajectories, 1152 blocks, 27648 heldout predictions per logical arm. 1176 committed checkpoints. 96 independent worker SIGKILL before target checkpoint, 96 after durable ACK, 192 recovery opens, 96 deterministic recomputations, 96 idempotent retries. Every recovered canonical state and cumulative output digest matched uninterrupted reference at checked boundaries. 61 recoveries with nonempty archive, 90 with pending buffer. Nine deliberately truncated BDW4 final-frame cases (three families, 25/50/75% truncation), all recovered previous whole checkpoint, retried and reopened. Zero provider calls. Total subprocess wall time 35.690470314 s includes process startup, inference, checkpointing and kill; not native storage latency.

No kill during actual native write or physical power loss tested. Deliberate WAL corruption is an incomplete-frame simulation, not evidence of acknowledged transaction loss in ordinary operation. No concurrent writer or production recovery guarantee. No stable core or BDR repo changes.

M9.2 will test archive transfer across independent synthetic sessions rather than resuming the same trajectory. Freeze learner and trust mechanism; compare empty, matched-source, and unrelated-source archives with no target feedback, matched historical calibration, and actual native BDR persistence. Assess benefit and negative transfer; archived source distributions are not general skills.
