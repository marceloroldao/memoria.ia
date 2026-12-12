# M9.0 — Native BDR checkpoint continuity results

Verified [CI 48996064042](https://github.com/marceloroldao/memoria.ia/actions/runs/48996064042), job 150701428641, isolated structural gate 48996063938 passed. Head 7bf26ea7465aadd9426f813f3c17907a68eb7bfa. Actual native BDR v1.2.0-rc4 commit 317882a00f041fc1568ff986af8016b09453f21a, ABI 2, no fallback.

48 independent trajectories (3 families x 4 sequences x 2 modes x 2 seeds), 2304 blocks, 55296 held-out queries per arm, 110592 total. Exact continuous vs persisted state/output parity on every block. 2352 durable checkpoints (49/trajectory), 192 close/reopen recoveries, including 45 with nonempty learned archives and 93 with pending evidence buffers; 23 admissions and 805 reused witnesses. 192 idempotent duplicates, 192 rejected conflicting duplicates, four negative checks (gap, wrong run, corrupt head before/after reopening). Zero provider calls.

Total native file bytes 2732664 (sum over 48 scratch roots at final checkpoint). Total measured save wall time 1265547543 ns (~538.1 us/save); close/reopen/load 83565881 ns (~435.2 us/reopen). Includes storage wrapper checks and canonical serialization; excludes simulation/inference and is CI workload-specific. Retaining every snapshot is intentional for this test, not a production size optimization.

Validated clean close/reopen of actual native BDR, not yet cold independent process restart, abrupt termination, power failure, general skills or transfer across sessions. Scoring counters are retained for audit, never used for cognition. No stable core, BDR repo or production database modification.

M9.1: independent subprocesses, explicit durable ACK followed by SIGKILL without close, then recover and continue. Test termination before checkpoint and after durable ACK; use native BDW4 torn-tail fixture only after inspecting existing pinned format/test. Require exact final and intermediate output/state parity, no extra sequence on retries, and prove nonempty archive and pending buffer coverage. Process-kill is not a physical power-loss test.
