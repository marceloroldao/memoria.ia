# M9.2 — Independent-session transfer results

Verified [CI 48997990202](https://github.com/marceloroldao/memoria.ia/actions/runs/48997990202), job 150707662441, structural gate 48997990141 passed. Head e1d35d6728b1db21e2b41d10d66367cc2958701c. Pinned native BDR RC4. 48 donor sessions, 2352 durable checkpoints, 13 nonempty archives, 15 admissions, 504 reused exact witnesses, 9216 donor historical labels. 96 independent targets, 4608 blocks, 110592 predictions per arm, 442368 total. 18432 common target historical labels, zero target admissions or provider calls.

| arm | checks | forced correct | guarded answered .95 | guarded wrong .95 | raw answered .95 | raw wrong .95 | replays |
|---|---:|---:|---:|---:|---:|---:|---:|
| empty | 18904 | 94821 | 59462 | 2674 | 59462 | 2674 | 0 |
| matched | 18641 | 94823 | 57038 | 2546 | 59811 | 2699 | 931 |
| matched_equal | 18894 | 94847 | 59221 | 2645 | 59608 | 2662 | 175 |
| unrelated_equal | 18903 | 94824 | 59487 | 2673 | 59526 | 2674 | 172 |

Matched vs empty: -263 checks (-1.39%), +2 forced correct, -2424 guarded answers, -128 guarded wrong; raw wrong increases by 25. Paired clustered descriptive 95% intervals checks/trajectory [-4.20859,-1.27083], forced accuracy [-.00060606,.00063318], coverage [-.02770567,-.01579612], wrong/all [-.00181772,-.00056062], selective risk [-.00131135,.00052083]. No superiority in precision or equal coverage, no amortization accounting donor training. Recurring checks 8435->8123 (-3.70%), churn 10469->10518 (+49). Original 7048->6750, independent 5346->5353, bursty 6510->6538. Only 26 matched-nonempty targets; equal-size nonempty comparison only 4 targets (two donors), too sparse for strong inference. Across all targets matched_equal vs unrelated_equal intervals for forced accuracy and risk span zero. Matching family was assigned by the experiment, not autonomously discovered. Synthetic source distributions are not general skills.

M9.3: freeze learner and build a candidate library from BDR-recovered donor archives; evaluate deterministic selection using exact verified residuals only, with abstention from transfer as an option. Select on evidence from prior target blocks, compare oracle-family assignment, no transfer, and autonomous routing, with explicit acquisition cost and independent fresh target seeds. Use compact candidate identity and provenance; no LLM, core or BDR changes.
