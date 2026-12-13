# M11.0 — LongMemEval external retrieval pilot results

Verified [CI 49044224805](https://github.com/marceloroldao/memoria.ia/actions/runs/49044224805), job 150857577411, structural gate 49044224735 passed. Head 7a16f0ec5c0ff1ec6db9d845e675a3bc80b8ad66. Dataset revision 98d7416c24c778c2fee6e6f3006e7a073259d48f, SHA256 d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442. All 24 balanced pilot questions have turn and session labels: 40 annotated turns and 40 annotated sessions in aggregate. 240 evaluations, zero provider calls, raw witness and read-only checks passed. Volatile canonical observations, no BDR durability test.

| arm | turns /40 | all turns /24 | sessions /40 | all sessions /24 | words delivered | operations |
|---|---:|---:|---:|---:|---:|---:|
| bm25 | 30 | 16 | 34 | 20 | 49461 | 288 |
| anchor | 30 | 16 | 34 | 20 | 55816 | 379 |
| plain_temporal | 30 | 16 | 31 | 18 | 58723 | 288 |
| anchor_temporal | 27 | 15 | 31 | 18 | 54248 | 379 |
| anchor_bridge | 27 | 15 | 35 | 21 | 81430 | 1040 |
| anchor_combined | 27 | 15 | 34 | 20 | 71452 | 1040 |
| old_combined | 29 | 15 | 32 | 19 | 66956 | 672 |
| direct_region | 20 | 10 | 31 | 17 | 89107 | 2358 |
| bridge_region | 23 | 13 | 33 | 19 | 88101 | 2358 |
| combined_region | 23 | 13 | 33 | 19 | 88101 | 2358 |
| exposed pool (scoring-only ceiling) | 33 | 18 | 37 | 22 | — | — |

BM25 turns by category knowledge-update 8/8, single-session-assistant 4/4, temporal-reasoning 8/9, single-session-user 3/4, multi-session 5/8, preference 2/7. Plain temporal preference 4/7, but multi-session 4/8 and temporal 7/9. Anchor_bridge has one additional complete session set, but fewer actual annotated turns. Session hits do not imply evidence-turn hits. Pool preference ceiling only 3/7; plain_temporal is outside the pool. No universal improvement. Region paths often select long turns: same 12-turn cap, not equal token budget. BM25 selection+witness .0850s total; combined_region .8935s, excludes shared initialization. Timings are descriptive CI measurements, not deployment latency.

Decision: freeze M11.0 implementation, evaluate every eligible non-abstention question outside the 24 pilot IDs separately, with exact coverage and matched turn cap. Report pilot and remaining split separately, optionally aggregate as full eligible split. Do not tune on pilot outcomes. No answer generation, dense/hybrid comparison or claims of official QA leaderboard performance. No stable core/BDR changes.
