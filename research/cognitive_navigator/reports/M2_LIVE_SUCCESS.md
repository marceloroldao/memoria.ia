# M2 first successful live feasibility run — 2026-12-11

Implementation 2f2e670c23c457a85cc7df9bd7f924ccb7e98797.
Run https://github.com/marceloroldao/memoria.ia/actions/runs/48710028221 (attempt 2, job 149732804978).
User replenished API credits and explicitly requested tests; reran the single live job. No recurring paid tests reactivated.

Outcome: citation_checked, exact answer correct, all three required witness IDs present, logical memory unchanged. Model gpt-6.1-terra; SQLite control backend. Six random synthetic facts including distractor; question did not contain the random answer or cat name. Five model calls; 11 tool calls (6 locate_text, 5 witnesses), 5352 input and 480 output tokens, 18699 input bytes, 11274.758 ms total, 11273.793 ms model, 0.693 ms tool dispatch. No core mutation. Raw synthetic report committed alongside this record. Timing is one observation, not a latency benchmark. No actual dollar charge available.

This demonstrates autonomous multi-step textual evidence discovery on real core in one synthetic case. It does not demonstrate R7 temporal state inference controlled by a model (temporal interpretation was model-side), complex structural traversal, conflict handling, generalization, robustness, RAG advantage, or procedural learning. Independent oracle tested exact answer and required witness set, not general semantic entailment. No private model reasoning stored.

Separate engineering regression run 48710028268: 34 existing passed (1 skipped), 14 MCN passed (3 skipped), 22 native BDR passed (0 skipped). These are overlapping suites, not additive distinct cases.
Next: prespecified held-out questions (including negative/conflict and distractors), equal-budget baseline controls and live BDR; bound spend before expanding. Manual live workflow remains unchanged.
