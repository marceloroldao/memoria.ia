# Evidence path offline regression — measured results

Implementation 800276e9f4bebf3a6430f0c0be4cb9490ef0dd89; native BDR pinned v1.2.0 RC4; corrected run https://github.com/marceloroldao/memoria.ia/actions/runs/48720748270. Three dedicated unit tests passed. First run 48720595748 failed the integrated benchmark because scripted policy did not consume final-only packet after six tool rounds. Corrected test double only; preserved exact scorer and budget.

| N | Corpus | Complete path exact answer/evidence | Premature conclusion | Tool calls complete | Tool time ms |
|---:|---|---|---|---:|---:|
| 100 | scale_indirect | PASS | unresolved (missing_or_extra_stage) | 6 | 0.414 |
| 1000 | scale_indirect | PASS | unresolved (missing_or_extra_stage) | 6 | 0.383 |
| 10000 | alternative | PASS | unresolved (missing_or_extra_stage) | 6 | 0.408 |

Both historical failure sizes and new synthetic microscope/lab corpus passed with scripted test policy, all 9 required witness citations, three premature responses rejected as unresolved, logical memory unchanged. Six tool calls per complete run, seven artificial model interface calls; zero real LLM/provider calls. Timing excludes memory preparation and is not LLM latency. Original failure produced controller identifier with only two witnesses. Here host declares stage terms and script follows known fixture grammar, extracting last token from returned witness; no learned policy or autonomous natural-language decomposition. No claim that earlier live LLM failure is fixed until retested with actual model. Unit test deliberately demonstrates a wrong semantic role can pass when a full structural chain contains that wrong value. Structural completeness is necessary but not semantic correctness. No general conflict/collection guarantee. Next: actual LLM proposes decomposition independently, compare host-contract vs model-contract and original guided navigator, add independent answer-role verification and adversarial negative cases; limit paid calls, record exact scorer and abstention rates.

Native regression: 2026-12-11T05:27:19.3565552Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T05:27:57.9501719Z 59 passed in 10.46s
2026-12-11T05:27:57.9833755Z 	Maximum resident set size (kbytes): 86196
Structural 34 passed/1 skipped; MCN 41 passed/13 skipped without native binding. Overlapping suites. No core or RC4 changes; old controller behavior remains default.

