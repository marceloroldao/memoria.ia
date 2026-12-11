# M2 finalization regression — measured results, 2026-12-11

Implementation 1d76e2881410da948222d9883ec8c323038f8f94.
Live run https://github.com/marceloroldao/memoria.ia/actions/runs/48712215213, job 149738056017.
Model gpt-6.1-terra; SQLite live backend. Fixed prior seeds 5165214194238028408, 11786771142990566923; fresh electronics seed 3408851152419763081.

| Case | MCN | Required citations | Full history | Model calls / tool calls |
|---|---|---|---|---|
| indirect | PASS | 3/3 | PASS | 7/6 |
| holdout_indirect | PASS | 3/3 | PASS | 7/6 |
| new_indirect | PASS | 3/3 | PASS | 5/6 |

Both previously failing cases now pass exact answer and required witness gate; each used the reserved finalization call. New electronics case passed early, with different search order and batched witness calls. No duplicate searches, no no-progress rounds. All three logical memory snapshots unchanged. This is evidence that the explicit engineering correction resolves the observed finalization failure, and that one new domain with same indirect-relation task shape was handled. It is not evidence of autonomous acquisition or independent general intelligence.

MCN 19 provider calls, 18 tool calls, 19123 input / 1227 output tokens, 36160.357 ms, 2.491 ms tool dispatch time. Full history 3 calls, 1213 input / 575 output tokens, 8944.647 ms. Combined 22 calls and 22138 tokens. Exact monetary charge unavailable. Full-history wins efficiency at this tiny scale. No equal-budget RAG comparison. Three cases, two repeated and one fresh, not a general accuracy estimate; prior pilot on collections/conflict/absence not repeated under this controller.

Engineering regression https://github.com/marceloroldao/memoria.ia/actions/runs/48712215066: 34 existing passed/1 skipped; 22 MCN passed/3 skipped; 30 native BDR passed/no skips. Overlapping suites. Native job 5.53 s, peak RSS 85276 KiB. Four new finalization tests use scripted provider doubles. Live API experiment still SQLite, no R7 temporal journal invocation. Manual-only paid workflow restored in 5964f48cfc6fbe96a6d1b4569af288b32ce340dd; core, RC4 and existing automations untouched.

Next: explicit R7 temporal journal live tool exercise, then evaluate scaling against matched controls; consider compact candidate handles and batching to reduce repeated context. No claim of procedural learning until observed trajectories are admitted and reused under independent controls.
