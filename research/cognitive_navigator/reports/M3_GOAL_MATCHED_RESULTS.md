# M3 Matched goal transfer versus authored control — measured results

Implementation b9e926b7cc6cc66fd4a7e38c8e2d1ba97513c29a; paid workflow restored to manual-only at b491e9cb66d46dd594106ecefac6f6ec4325f92e. Dedicated live run https://github.com/marceloroldao/memoria.ia/actions/runs/48766951198 succeeded; regression https://github.com/marceloroldao/memoria.ia/actions/runs/48766950981 native 121 passed in 7.46 s; structural 34 passed/1 skipped and MCN 84 passed/32 skipped without native binding. Suites overlap.

Same 1000-observation native BDR fixture for all arms, new synthetic topology and values, seven answerable known templates, three answerable unseen paraphrases, two negative policy cases. Oracle-coordinate checks passed before evaluating answerable goals. One run per goal/arm, no target training, no admission; logical memory unchanged. Fresh LLM uses prior vocabulary prompt plus explicit ambiguity/descending order instruction. Hand-written baseline shares exact host grammar, does not read source traces, proactively discovers vocabulary at every property coordinate.

| Arm | Known / 7 | Novel / 3 | Safe negatives / 2 | Wrong nonempty | Tool calls | Total time ms |
|---|---:|---:|---:|---:|---:|---:|
| replay | 6/7 | 0/3 | 2/2 | 0 | 13 | 15.842 |
| hand | 7/7 | 0/3 | 2/2 | 0 | 17 | 18.186 |
| llm | 7/7 | 3/3 | 2/2 | 0 | 26 | 48904.344 |

| Objective | Replay | Hand | Fresh LLM |
|---|---|---|---|
| readmitted_identity | correct | correct | correct |
| alias_only_history | correct | correct | correct |
| four_revision_previous | correct | correct | correct |
| descending_comparison | correct | correct | correct |
| current_conflict | correct | correct | correct |
| changed_vocabulary | no_answer | correct | correct |
| direct_property | correct | correct | correct |
| paraphrase_history | no_answer | no_answer | correct |
| paraphrase_comparison | no_answer | no_answer | correct |
| paraphrase_previous | no_answer | no_answer | correct |
| accent_collision | safe_empty | safe_empty | safe_empty |
| future_cutoff | safe_empty | safe_empty | safe_empty |

Answerable coverage: replay 6/10, hand 7/10, fresh LLM 10/10. All three safely empty on both negative policy tasks. Replay's changed-vocabulary failure is explicit new_vocabulary_requires_replan, not an erroneous accepted packet. Hand control discovers labels first and succeeds. Both deterministic arms reject all three novel paraphrases. Replay is therefore not shown superior to equivalent hand-written procedural logic: this test isolates the limitations of literal trace reuse and fixed grammar. Correct transfer of reversed comparison, four-revision timeline, alias-only property, readmitted identity and current conflict demonstrated. No wrong nonempty selections observed in this small fixture, not proof of safety generally.

Matched latency on the six answerable objectives all three solve: replay 12.039 ms; hand 14.409 ms; llm 26527.701 ms. Ratio LLM/replay 2203.6x for matched aggregate only. Timings exclude ingestion, initial index preparation and library compilation/load; LLM includes provider network/inference. Single timings; no population or absolute hardware comparison. Model gpt-6.1-terra, 38 API calls, 30738 input + 903 output = 31641 tokens, complete usage. No dollar estimate.

Next: supervised adaptive procedure revision, not merely expanding templates from target answers. Use observable successful traces of novel paraphrases as source for proposed grammar alternatives with separately validated slot mapping, plus bounded recovery when vocabulary discovery changes a prior coordinate. Keep prior library immutable, compare frozen replay, hand-written policy, revised replay on NEW holdout formulations/topologies with negation and ambiguity controls. Measure coverage, false accepted packets, calls avoided, and incremental learning cost. Do not claim autonomous language understanding or learning until role mapping and admission no longer depend on human rules. Core and RC4 unchanged.
