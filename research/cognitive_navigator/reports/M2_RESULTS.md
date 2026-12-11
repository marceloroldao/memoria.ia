# M2 measured outcomes — 2026-12-11

Initial implementation c75cb6215fbfb5d8c4a89f804f5c33a487a282f0.
Structural gate https://github.com/marceloroldao/memoria.ia/actions/runs/48709880459:
- Existing selected regression: 34 passed, 1 skipped, 0.38 s.
- MCN suite: 14 passed, 3 skipped, 4.10 s; peak process RSS 43116 KiB.
- Native BDR job: 22 passed, 0 skipped, 6.16 s; process wall 6.44 s; peak RSS 85128 KiB.
- Scripted model doubles test controller behavior only. No autonomous LLM success shown.

Live experiment attempt 1 https://github.com/marceloroldao/memoria.ia/actions/runs/48709880434: legacy gpt-5.6-luna provider error, one attempted call, zero tool calls, 1173 ms, no response, logical memory unchanged; usage unavailable.

Retry implementation 2f2e670c23c457a85cc7df9bd7f924ccb7e98797; live run https://github.com/marceloroldao/memoria.ia/actions/runs/48710028221: gpt-6.1-terra, HTTP 429, one attempted call, zero tool calls, 987 ms, no answer, logical memory unchanged. No specific provider error code was available. Do not infer whether the problem is rate limit, quota, or another account restriction. Usage unknown. Report generation succeeded; experiment did not. No further automatic paid retries. Live workflow is now manual-only (on experimental branch).

Next: an independently available local model or an authorized provider with working quota. Run the synthetic case, verify exact answer and all required witnesses, then extend to held-out questions and equal-budget controls. No claim of autonomous navigation, semantic entailment, RAG advantage or procedural learning yet. The core and RC4 remain untouched.
