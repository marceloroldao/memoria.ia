# M12.1 — Planner capacity results

Verified [CI 49122188868](https://github.com/marceloroldao/memoria.ia/actions/runs/49122188868), pin and six retrieval jobs plus aggregate job 151108634436 passed; isolated structural gate 49122188712 passed. Head 1fd7cde93318bec35593a0441f6553c3e2566a56. Qwen2.5-1.5B-Instruct revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306. Same 24 IDs and five output arms as M12.0, 120 evaluations, 39 annotated turns and sessions. Original dense parity passed (33/39 turns,20/24 complete); original top48 ceiling 39/39. Zero paid provider calls, witness and read-only checks passed.

| arm | turns /39 | complete /24 | sessions /39 | complete sessions /24 |
|---|---:|---:|---:|---:|
| dense_original |33|20|37|22|
| lexical_views_fusion |30|18|36|21|
| lexical_views_balanced |32|19|37|22|
| planner_views_fusion |33|20|37|22|
| planner_views_balanced |33|20|37|22|

Only 1/24 valid plan; 23/24 JSON parse rejection, zero shape/string/duplicate rejections. M12.0 5/24 accepted, no rejection subtypes logged. 902 generated tokens, 249.740s summed generation vs 58.901s in M12.0 (4.24x descriptive CI ratio). Larger model did not improve strict protocol compliance or retrieval. All original, lexical and planner candidate pools contained all 39 annotated turns and sessions; no evidence availability gain. Cannot infer semantic incapacity from parsing failures. Syntax failures are not yet diagnosed as fences, extra prose or truncated output. Same question IDs; no independent validation or answer accuracy claim.

M12.2 implemented separately (workflow head 14e0a00e578fdcb409ed71ea1b2360535f0c0d4d, run 49123182291) to isolate exact output format without retrieval. Compare pinned models, original JSON strict and complete-fence unwrapping, plus two numbered lines, same distinctness/string bounds and 96-token cap. No model output text saved. If format acceptance improves, validate semantic retrieval separately. Core/BDR unchanged.
