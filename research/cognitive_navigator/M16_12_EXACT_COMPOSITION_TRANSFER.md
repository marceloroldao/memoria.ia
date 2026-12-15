# M16.12 — Exact composition transfer (2026-12-15)

**Outcome:** structural transfer demonstrated; efficiency/admission gate FAIL. Do not admit generation 4 or switch the fixed baseline.

## Protocol
- Base commit: `04252074178cf13eace1eeb1191e3ea11deb72d7`.
- Frozen library: 8 schemas, SHA-256 `0d8891474fcdac062ffa19bd8ba6ebece147a26272cdd2a217a1d5d3322ec5a7`. No acquisition.
- Four fresh seeds, seven synthetic families (28 cases), random role/edge order, two domains per role; partial/full checkpoints and three randomized run orders.
- Positive families: gen7 + typed gen1, gen9 + star gen1, two gen7 blocks. Negative controls: connected cross-veto, typed-veto, disjoint product; separate no-binding conflict.
- Inputs deliberately constructed from frozen schema templates; whole goals absent from library (28/28). This is an exploratory structural transfer benchmark, not discovery of arbitrary real-world skills or an independent natural-language benchmark.
- Aware planner probes candidate separator branches of gen3-capable size using existing exact incremental bijection, caches probes per request, prefers witnessed gen3 composition. It executes the unchanged structural contract and validates every proof against the independent Cartesian oracle. Speculative matches are not counted as selected composition.
- Four arms: global join, compiler, fixed incremental library planner, aware planner. All meters include planning cost; timing is sum of checkpoints in each repeat, median across three repeats. No LLM/provider.

## Results
| Metric | Global | Compiler | Fixed | Aware |
|---|---:|---:|---:|---:|
| Metered work | 14692 | 81036 | 81722 | 114662 |
| Median total latency (ms) | 18.70 | 101.13 | 148.54 | 210.77 |
| Planning work | 1216 | 55578 | 56168 | 90180 |
| Positive connected gen3 transfer | 0/12 | 0/12 | 8/12 | 12/12 |

- 224/224 first-repeat arm/checkpoint proof comparisons; all three repeats assertion-checked (672).
- Selected nested gen3 on 20/28 full cases vs 12/28; connected composition on 16/28 vs 8/28 (includes structurally composable conflict with zero answers).
- Cross/typed negative controls: zero gen3 reuse; disjoint products not counted as connected composition.
- 112 capped executions, 110 refused without partial answer; 28 temporal updates (12 changed outcomes), 28 reorderings, 28 empty-library fallbacks.
- 72 final bindings, 1,824 witness factors. No core/BDR edits.
- Work +40.3% vs fixed; median latency +41.9%. Worst stratum g7_g7: 15094 -> 44174 work, despite identical selected gen3 counts.
- Global is fastest here; small domains and highly selective conjunctions favor the global join. No RAG or large-context claim follows.

## Gate
- disconnected: PASS
- empty_library: PASS
- exact: PASS
- improvement_in_composition: PASS
- latency_vs_fixed: FAIL
- nested_transfer: PASS
- novel: PASS
- reordering: PASS
- safe_budgets: PASS
- stratum_no_regression: FAIL
- updates: PASS
- veto: PASS
- work_vs_fixed: FAIL
- work_vs_global: FAIL
Overall: **FAIL**, retain fixed incremental baseline. M16.13 should isolate separator-probe work and attempt indexed, bounded recognition of composable subgoals before deciding whether to acquire generation 4. Do not relax proof requirements.

Raw records: `m16_12_heldout_raw.json.gz.b64` (base64 decode then gzip decompress). Reproduce: `PYTHONPATH=src:. python -m research.cognitive_navigator.exact_composition_transfer_gate > reproduced.json`. CI checks all deterministic per-case counters and selected schema IDs, not environment-dependent nanoseconds.
