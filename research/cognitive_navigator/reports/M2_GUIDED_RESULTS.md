# M2 guided follow-up — measured results

Implementation 74abc06d55d0d8d0b14b65c727aabd388dbfb527.
Live run https://github.com/marceloroldao/memoria.ia/actions/runs/48711682015, job 149736267147.
Model gpt-6.1-terra, SQLite control backend. Previous case fixed seed 5165214194238028408; holdout seed 11786771142990566923.

| Case | Final answer and citation gate | Required witnesses retrieved (independent post-hoc check) | Full-history reference |
|---|---|---|---|
| indirect | FAIL — budget_exhausted | YES (3/3) | PASS |
| holdout_indirect | FAIL — budget_exhausted | YES (3/3) | PASS |

Both cases performed exactly three locate_text and three witnesses calls, alternating discovery and inspection. No duplicate searches, no no-progress rounds. The prior failed regression had ten searches and zero witness calls; now all required observations were delivered, but the six-round cap left no model round for the final response. This is a retrieval/procedure improvement, not a successful end-to-end answer. No claim of learned skills. The evidence-delivery check is post-hoc and must not replace the predeclared final answer score: MCN 0/2; full history 2/2. The controller incorrectly uses the same round allocation for tool planning and final response. Next fix: reserve an explicit finalization round (or use seven/eight total rounds), allow a final-only model action after tool budget, test with scripted model at exact boundary, then rerun both fixed seeds with a fresh holdout if authorized. Do not fabricate an answer from delivered observations. The current gate cannot certify semantic entailment.

MCN 12 model calls, 12 tool calls, 11978 input and 430 output tokens, 16179.716 ms. Full history 2 calls, 802 input and 382 output tokens, 5757.859 ms. Combined 14 paid calls, 13592 tokens; monetary charge unavailable. Logical memory unchanged in both. No duplicate search; no stalled round. Full-history remains more efficient at this size. All fixtures synthetic. No R7, native BDR live model, RAG comparison or procedural learning demonstrated.

Engineering regression https://github.com/marceloroldao/memoria.ia/actions/runs/48711681904: 34 existing passed/1 skipped; MCN 18 passed/3 skipped; native BDR 26 passed/0 skipped. Suites overlap. Native job 7.36 s, peak RSS 85320 KiB. Manual-only paid workflow restored in 527ae4ab8f6f16d17d1ec535a0e5033b6ac2c1c2. No additional paid calls authorized by this cycle beyond its 14-call ceiling. Core, RC4 and other automations untouched.
