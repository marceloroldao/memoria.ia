# M6.7 — calibrated prequential expert weighting

Implementation bf3cac56ab909d569dfd68e7d7c870e3c37490b5. Local Python 3.13.5 run completed; canonical JSON SHA256 7f47608633d0312f7ca46f3c2ea7281e8a9f74c734554cef13095d1db91b71a5. M6.6 CI 48924326581 and structural gate 48924326515 passed.

96 calibration episodes (12 per eight M6.6 modes), 180 disjoint test episodes (20 per nine modes), five blocks each. Test adds unseen4 ABUBU, where U is archived regional B XOR four arbitrary cells; absent in calibration. 11,520 calibration and 21,600 test holdout labels. Common archive across arms, 16 active fit queries selected by fresh model, eight subsequent challenge queries (next randomized available inputs). All arms use the same 24 verified labels before holdout prediction. Challenge scores computed prequentially before each label, then all experts updated. Same archive admission after predictions via M6.6 repair candidate rule. No additional consolidation supervision. Shared archive isolates controller quality, not end-to-end autonomous selection of query/admission strategies. No verified labels from the 24 held-out inputs enter test training. Original competence assumed known, residual binary domain. 

Experts: fresh, exact recall, local repair. Fixed uniform mixture and adaptive mixture weights proportional to exp(-beta * cumulative challenge log loss), reset per block. Beta selected on calibration holdout log loss from [0,.25,.5,1,2,4]; best 4 (loss .05653123 vs .06662461 uniform, .05654619 beta 2). Fixed beta and per-arm thresholds frozen before testing. Calibration threshold is 80th coverage percentile (ties accepted). Separate offline exact 80% coverage diagnostic ranks confidence without labels, then scores top 17,280; not an online operating policy.

| arm | fixed .95 C/W/A | calibrated C/W/A | matched 80% C/W/A | forced correct | test mean log loss |
|---|---|---|---|---:|---:|
|fresh|18132/71/3397|17811/69/3720|17211/69/4320|20896|.108932|
|recall|18162/69/3369|17932/69/3599|17211/69/4320|20902|.123124|
|repair|19692/100/1808|16682/52/4866|17218/62/4320|21098|.066634|
|uniform|18152/69/3379|16799/45/4756|17229/51/4320|20924|.077707|
|controller|19608/102/1890|16899/49/4652|17225/55/4320|21096|.068173|

Controller does not dominate: at matched coverage uniform has 4 fewer errors; repair has lower log loss and 2 additional forced correct; at fixed .95 repair has 84 more correct and 2 fewer wrong. At calibrated thresholds controller emits 100 more correct but 4 more wrong than uniform; actual coverage differs. Unseen4 calibrated C/W/A: fresh 1523/23/854, recall 1561/21/818, repair 1478/28/894, uniform 1354/18/1028, controller 1453/23/924. Calibration archive admissions 87, zero incorrect; test 163, two incorrect. No evidence of safe autonomous admission. Thresholds are confidence ranking cutoffs, not validated posterior calibration guarantees. No significance estimates, physical system, noisy verification, native BDR integration, production promotion, or LLM calls. Core unchanged. Next M6.8: retain uniform mixture as baseline; investigate calibration on disjoint seeds with region-sensitive abstention and uncertainty about error density, compare at matched coverage and with noisy verified witnesses. 
