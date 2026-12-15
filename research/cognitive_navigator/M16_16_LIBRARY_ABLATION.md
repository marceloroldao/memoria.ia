# M16.16 — Library ablation and contradiction screening (2026-12-15)

Base 155195aee40807f1ebbf9a5a968ba02588e53830. M16.15 reproduction succeeded. The isolated native BDR job failed before compilation: apt update received HTTP 403 from packages.microsoft.com Ubuntu 26.04 repository (run 49677404721, job 153017352703). Pin both isolated workflow jobs to Ubuntu 24.04, retaining exact BDR dependency and all checks. This is an infrastructure correction, not a confirmed native test pass.

## Protocol
Frozen eight-schema library unchanged; four fresh seeds 1616201–1616204, three template-derived graph families, each with matched positive/negative evidence sets (same roots, goal graph and unaffected witness IDs). 24 cases, 48 checkpoints, 24 incomplete, three randomized repeats. Heterogeneous domain sizes 2–3; two negative families remove all support for one edge, third replaces one triangle equality with cyclic shift, so each relation has support but joint binding is impossible. Independent M16.15 oracle reconstructs active facts and witnesses and enumerates fixed-role assignments. Compare global, conventional compiler, same bounded planner with empty library, refined planner with frozen library, screened global and screened refined. Screening builds current domains and stops only on empty domain or a relation with no satisfying pair. This is exact for the current partial domains; does not assert final impossibility while exploration remains incomplete. No permanent contradiction cache. Remaining inputs use unchanged exact solver. Full interface validated including screened leaf. Caps include screening and subsequent solve. No LLM calls, no core or BDR change.

## Results
| Arm | Work | Median summed latency ms |
|---|---:|---:|
| Global | 190020 | 380.405 |
| Compiler | 262015 | 397.555 |
| Empty library | 241971 | 396.425 |
| Refined library | 285876 | 504.729 |
| Screened global | 193082 | 345.972 |
| Screened refined | 225489 | 374.988 |

Screened refined vs refined: work -21.12%, time -25.70%. Screening bypassed 28 of 48 checkpoint solves per screened arm, including 8 full zero-support cases; four full locally-supported contradictions require exact solver. All 12 positive full cases compose under both library arms. Full positive workload totals across partial/full checkpoints: global 182198, compiler 215973, empty 205951, refined 221847, screened global 184138, screened refined 217028. Library alone is +18.14% aggregate work vs same planner empty and +7.72% positive work; not evidence of speed benefit from acquired skills. Screened refined +16.78% work vs screened global, +8.39% elapsed. 288 first-repeat exact comparisons (864 over repeats), 4412 final bindings, 117654 witness factors; 4416 bindings and 117762 factors across checkpoints per arm. 240 cap checks, 176 incomplete, 24 updates (11 changed outcomes), 24 reorderings. Same selected fixed solver plan/parents whenever screen does not exit early.

Gate 8/13; failures library_work_vs_empty, library_positive_vs_empty, library_positive_vs_compiler, screened_library_vs_global, latency_vs_screen_global. No production promotion or generation 4. Screening is a useful sound algorithmic optimization; not a learned capability. Meter counts operation proxies and does not measure sorting/comparison/allocations individually. Timing excludes common preparation and library construction. Synthetic template-derived families are not independent real-world generalization or long-context RAG benchmark. Next M16.17: measure amortized reuse of verified structural plans over repeated goals with fresh evidence snapshots, compare same topology compiled once without library, acquired schema and global, include all lookup/validation/invalidation costs and exact witnesses, explicitly distinguish stored plan reuse from answer caching. Do not claim memory-specific advantage without equal-cache controls.

Raw SHA-256 d8ca922db3ff578384bcb6201a549fca6741269ff8e9af0964f99c3553d9ccc3. Reproduce PYTHONPATH=src:. python -m research.cognitive_navigator.library_ablation_gate. CI verifies deterministic counters, parent traces, and oracle assertions; timing remains machine-dependent.
