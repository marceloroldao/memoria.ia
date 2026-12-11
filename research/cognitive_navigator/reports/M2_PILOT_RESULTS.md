# M2 four-case pilot — observed results

Implementation 1552f5461082c417fcbe0c003408dfa5fa4eedf5.
Live run https://github.com/marceloroldao/memoria.ia/actions/runs/48711060334, job 149734186640.
Model gpt-6.1-terra; SQLite backend; seed 5165214194238028408.

| Case | MCN | Full history |
|---|---|---|
| Indirect relation | FAIL: unresolved, 10 locate_text calls, zero witnesses | PASS |
| Collection | PASS: exact three names and three required citations | PASS |
| Conflict | PASS: both conflicting witnesses retrieved, conflict abstention | PASS |
| Absent | PASS: unresolved; no proof of exhaustive search | PASS |

MCN 3/4, full history 4/4. MCN false abstention on one answerable case; no wrong asserted answer observed. Logical memory unchanged in all 4 cases. MCN 12 model calls, 23 tool calls, 11931 input / 843 output tokens, 19873.635 ms total, 4.244 ms tool time. Full history 4 calls, 1506 input / 424 output tokens, 7789.799 ms. Total 16 provider calls; exact monetary charge unavailable. Full history wins this small-context reference on accuracy, tokens and latency. No general RAG conclusion, equal-call-budget comparison, or claim of cost advantage. Four synthetic templates are not a representative benchmark.

Regression run https://github.com/marceloroldao/memoria.ia/actions/runs/48711059743: existing 34 passed, 1 skipped; MCN 16 passed, 3 skipped; native BDR 24 passed, no skips. Suites overlap; live test did not use native BDR.

Failure diagnosis: the model repeatedly searched but never called witnesses despite using locate_text ten times. The trace confirms this behavior; exact fragments and candidate IDs are not persisted (only digests), so the reason cannot be determined from this report. Next: explicit tool semantics and response examples, record sanitized observable arguments and candidate counts for synthetic fixtures, discourage repeated searches when candidates exist, cap no-progress cycles, rerun same seed as a regression and a fresh seed as holdout. Do not add domain grammar. Investigate R7 model tool use separately. Manual-only pilot workflow restored in 0b433f746a357c6cd02d79a0c2f2667f123e4e55. No more paid runs in this cycle. Core, RC4 and other automations unchanged.
