# M5.9 Archived witness reliability regimes

Implementation cf56768fc97607892c38e79a4d1aab5844615320. Benchmark actually executed in local Python container. Canonical JSON SHA-256 b847cc2d01a116144931d08c91b1afaaeaed044eae11615b6399b536f525f674; integer-only digest 9da70c4c24901bd766036d64c3ffc4d8d532b29849b30d9754301c1f6fceb601. M5.8 CI 48917703502 passed; structural gate 48917703386 initially in progress.

240 episodes (60 distinct seeds per mode), 1000 steps (five 200-step phases), 96 verified historical A error patterns. A: independent flips .04/.12/.30. B: .75 common shock for first two with additional .03/.06 flips, third .08. C: .65 common shock for last two with .04/.07 flips, first .08. Sequences AAAAA, ABBBB, ABAAA, ABCBA. Same streams and verified labels per arm, every fourth prediction verified after prediction, 250 feedback labels per episode. No regime labels to learner. All arms estimate joint eight-pattern distributions with Laplace smoothing. Fixed-share comparator uses frozen/cumulative/recent16/recent48 experts as M5.8. Archive arm uses frozen snapshots plus recent16, same .04 fixed share. Candidate fitted on preceding 24 verified patterns, evaluated on subsequent 16, admission requires >=.20 nats mean loss improvement over best archived snapshot and >=.25 total variation distance from all snapshots. Periodic check every 8 verified observations, min 40 observations since admission, cap 5 snapshots including genesis. New archive receives .25 mixture mass. All thresholds are design constants, not independently tuned.

| mode | frozen C/W/A | recent16 C/W/A | fixed-share C/W/A | archive C/W/A |
|---|---|---|---|---|
| stationary |50956/410/8634|26050/74/33876|49951/317/9732|47448/280/12272|
| shift |21381/31908/6711|24920/632/34448|28417/1077/30506|21351/698/37951|
| return |43519/8403/8078|24062/316/35622|36561/600/22839|36878/521/22601|
| novel_return |29965/16458/13577|19004/554/40442|24356/872/34772|22437/678/36885|

Totals (240000 per arm):
| arm | correct | wrong | abstain | forced correct | mean log loss |
|---|---:|---:|---:|---:|---:|
|frozen|145821|57179|37000|170205|.866103|
|recent16|94036|1576|144388|216180|.284493|
|fixed-share|139285|2866|97849|219991|.238384|
|archive|128114|2177|109709|220329|.243095|

Archive +338 forced correct vs fixed-share, 689 fewer selective errors but 11171 fewer selective correct, lower coverage (54.29% vs 59.23%) and slightly worse log loss. No global dominance. First 64 steps of B return in ABCBA: forced correct frozen 1121, recent16 3040, fixed-share 2829, archive 3151 (3840 each). Archive 322 extra forced correct vs fixed-share, 31.85% fewer forced errors. Selective counts archive 208/36/3596 vs fixed-share 214/84/3542: low coverage. First 64 A return forced correct archive 3379 vs fixed-share 3367 and frozen 3683. Stationary false admission 2/60 episodes (2 admissions), shift 60/60 (117 admissions), return 60/60 (67 admissions), novel_return 60/60 (159 admissions). Admissions by phase for ABCBA [0,63,63,33,0]; redundant/mixed-regime snapshots possible, no semantic regime identity proof. Maximum observed archive count 4 including genesis. Permanent shift archive coverage inferior to fixed-share and recent16. Benchmark isolates witness decoding, not integrated M5.7 unknown hypothesis. No BDR persistence, noisy verification, runtime/RSS, independent tuning, or statistical significance claims. Zero LLM calls, no changes to core. Next: reduce redundant admissions via segment purity / predictive validation against recent baseline, and integrate structural model mismatch with temporal witness reliability using verified evidence and held-out target inputs.
