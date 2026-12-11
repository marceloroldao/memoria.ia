# M1 measured results — 2026-12-11

Implementation commit b92feacb1865ca32f9c02d0a793c7b3c57ba3149
CI run https://github.com/marceloroldao/memoria.ia/actions/runs/48709272085

| Job | Tests passed | Skipped | Pytest time | Process wall | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Structural: existing regression | 34 | 1 | 1.05 s | 1.23 s | 43752 KiB |
| Structural: MCN | 10 | 3 | 1.73 s | 1.85 s | 41212 KiB |
| Native BDR and persistent core + MCN | 18 | 0 | 3.53 s | 3.83 s | 82676 KiB |

Native dependency: Resolutive-DB v1.2.0-rc4 commit 317882a00f041fc1568ff986af8016b09453f21a, genuine Python native extension, no fallback. The 18 passing tests are 5 existing persistent trajectory tests and 13 MCN tests (7 M0 and 3 M1 scenarios each on SQLite and native BDR). Native job user CPU 3.22 s, system CPU 0.33 s. These metrics are process-wide, not per-query latency. No model calls were made.

The M1 tests use real persisted text observations, not mocked core responses. They validate cold reopen, canonical text-to-address mapping, provenance, scoped retrieval, unknown address abstention, tampered witness rejection, large address wire fidelity, dispatch allowlist and output limits. Logical memory snapshots remain unchanged during queries. They do not establish physical byte-for-byte database invariance, prompt-injection resistance of an LLM, language comprehension, network isolation, scalability or commercial advantage. A human-authored operation sequence was used, not autonomous agent planning.

Next: a provider-independent tool loop with real model calls, independent held-out randomized fixtures, evidence scoring, and fair controls. Keep MCN separate from RC4 and do not admit LLM outputs.
