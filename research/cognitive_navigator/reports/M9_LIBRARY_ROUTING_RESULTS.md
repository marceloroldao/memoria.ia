# M9.3 — Autonomous library routing results

Verified [CI 49003330148](https://github.com/marceloroldao/memoria.ia/actions/runs/49003330148), job 150724988005; structural gate 49003330076 passed. Head 87448da8ed3aa1f38e809acfad117e3d2c04dacf. Native BDR RC4. 48 donors, 2352 checkpoints, 12 admissions, 584 reused witnesses, 12 unique content-addressed candidates, one durable library checkpoint. 96 targets, 4608 blocks, 110592 held-out queries/arm, 331776 total. Historical labels 9216 donor + 18432 common target. Zero extra selection labels, target admissions or provider calls.

| arm | checks | forced correct | guarded answered | guarded wrong | raw answered | raw wrong | active | cross-family | switches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | 18725 | 94674 | 59641 | 2775 | 59641 | 2775 | 0 | 0 | 0 |
| autonomous | 19142 | 94821 | 57726 | 2551 | 60308 | 2706 | 1551 | 470 | 1271 |
| family_restricted | 19103 | 94820 | 57787 | 2572 | 60193 | 2673 | 1224 | 0 | 934 |

Autonomous vs empty: +417 checks (+2.23%), +147 forced correct, -1915 guarded answers, -224 guarded wrong. Conditional clustered descriptive 95% intervals forced accuracy [.000434,.002261], checks/trajectory [2.65599,5.98984], coverage [-.020798,-.013753], wrong/all [-.002930,-.001203], selective risk [-.003830,-.000993], Brier [-.003481,-.001303]. Autonomous vs family-restricted forced accuracy interval [-.000208,.000262], checks interval [-.27083,1.07292], no equivalence margin. Guarded wrong/all [-.00028935,-.00007234]. No matched-coverage comparison. 

| family | empty forced | autonomous forced | empty checks | autonomous checks | autonomous cross-family |
|---|---:|---:|---:|---:|---:|
| original | 31797 | 31745 | 7076 | 7102 | 102 |
| independent | 31787 | 31797 | 5340 | 5367 | 263 |
| bursty | 31090 | 31279 | 6309 | 6673 | 105 |

Original forced accuracy difference interval [-.002116,-.000841], negative transfer despite lower guarded wrong counts. Bursty forced gain [.002496,.007813], at added cost. Independent family-restricted arm identical to empty, due to no selected candidate. Cross-family origin is not proof of compatible or beneficial transfer. Switches include transitions to/from no candidate. All results conditional on one small donor library, four seed clusters/mode, descriptive intervals without multiplicity correction; no universal benefit or production claim. Donor cost not amortized. No stable core or BDR changes.

Next M9.4: held-out prior-witness temporal validation for candidate activation, comparing the existing likelihood router to a chronological fit/challenge router with independently frozen thresholds. Preserve no-transfer option and measure negative transfer by family, verification cost, actual CPU and coverage. No current-block truth or extra labels.
