# M3.7 Temporal regime recall — synthetic pilot

Implementation 739f7260afbc3afd22cd17ee11aff51381d3d4dd. Local Python execution returned SHA-256 6193253a9706eeac81be5197e3a34e48db0bb44e9710f685d25409ea718bffb2.

120 seeded episodes (30 per condition). Five independent binary sources, 10% missing readings, two separately supplied historical batches of 96 verified observations each. No true rates or change times given to learner. Online trusted feedback every fourth step after prediction (7272 samples offered per arm across episodes). Each episode starts in regime B, then returns to A, changes to novel C, remains stable B, or gradually interpolates from B to A over 64 steps. Recent window 16 labeled samples; selection compares two archived rate estimates and recent estimate on last 8 labeled samples, requires likelihood ratio >=4 against every competing candidate; else uses recent estimate. Recent estimate fitted partly on selection evidence, so selection is not independently validated. No paid provider calls.

Correct/wrong/abstain, 3840 evaluations per condition (960 for return32):

| Phase | Frozen | Cumulative | Window | Recall | Oracle |
|---|---|---|---|---|---|
| Return128 | 1979/1861/0 | 3199/641/0 | 3278/558/4 | 3327/511/2 | 3670/170/0 |
| Novel128 | 2307/1533/0 | 2236/1604/0 | 3292/547/1 | 3292/547/1 | 3637/203/0 |
| Gradual128 | 2483/1357/0 | 3250/590/0 | 3325/515/0 | 3341/499/0 | 3576/261/3 |
| Stable128 | 3650/190/0 | 3503/337/0 | 3596/244/0 | 3595/245/0 | 3664/176/0 |
| Return32 (subset) | 490/470/0 | 783/177/0 | 611/347/2 | 632/327/1 | 918/42/0 |

Recall reduces return128 errors by 8.42% versus recent window, but is worse than cumulative memory in early return32. Archived A selected 432/3840 return evaluations; B selected 4; recent selected 3404. Novel condition selects B four times and never A; accuracy equals window. Stable condition recall slightly degrades window and loses to frozen. Results do not establish statistical significance or generalization. Historical episode segmentation provided externally, no autonomous regime formation, no BDR persistence, no correlated failures, no real sensors. Threshold fixed as pilot design; no independent tuning set. Next: predictive mixture of archive and recent estimates, independent prequential scoring, faster adaptation and confidence calibration before BDR integration. Prior M3.6 CI and structural gate passed (48861692085, 48861692000). Core and RC4 untouched.
