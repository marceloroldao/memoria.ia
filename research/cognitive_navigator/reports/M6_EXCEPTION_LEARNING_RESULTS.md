# M6.4 Local exception learning

Implementation c7ee944673bc49eed3558ab7c775bcba1a0662ac. Actually executed locally using Python standard library. Canonical result SHA-256 2ec28e300d3eae00241a780ed55fce1e9286c82847bdb840292ce0fd5e1af623. Prior M6.2/M6.3 CI run 48920631448 failed BEFORE running Python: pinned Python 3.13.5 unavailable on Ubuntu 26.04. Structural gate 48920631408 passed. Workflow fix d9210365403b028d987e47d53671d42809c18db6 uses 3.13; reproduction not yet confirmed.

500 independent seeded scenarios, 100 each stable, structured, random8, global, outside. Base competence is a complete historical 64-entry parity truth table from noiseless verified observations; not acquired by M6.1 pipeline. Current residual is zero, one of 160 conjunction regions (three fixed binary roles, eight cells), eight random changed cells, all cells inverted, or 24 random changed cells. 40 query candidates and 24 disjoint holdout cells per episode. No noisy verification or unverified witnesses in this isolation test. 8/16/24 exact queries; all strategies matched per budget. Reject uses base only if no verified contradiction; patch uses exact consensus over stable/structured/global residuals; mixture adds uniform eight-cell changes and iid fair residual model; prior masses .2/.4/.2/.1/.1 fixed by designer. Mixture predicts only at .95 nominal probability. Active uses same mixture with maximum marginal predictive variance. The random8 alternative integrates subsets analytically via combinatorial likelihood; outside model is deliberately misspecified for exactly 24 random changes. The region_exact diagnostic checks unique correct residual in the restricted stable/region/global set, not posterior certainty; forced_correct field uses mixture's forced prediction on each policy's acquired evidence, not forced prediction of reject/patch.

| budget | reject C/W/A | patch C/W/A | mixture C/W/A | mixture_active C/W/A |
|---|---|---|---|---|
|8|3684/252/8064|4402/292/7306|4303/152/7545|4821/152/7027|
|16|2789/91/9120|5340/133/6527|6684/131/5185|7361/59/4580|
|24|2472/24/9504|6339/34/5627|7116/40/4844|7238/26/4736|

16-query breakdown:
| mode | reject | patch | mixture | mixture_active |
|---|---|---|---|---|
|stable|2400/0/0|585/0/1815|1880/0/520|2400/0/0|
|structured|198/42/2160|1856/0/544|1908/23/469|2368/0/32|
|random8|191/49/2160|486/122/1792|483/97/1820|178/50/2172|
|global|0/0/2400|2400/0/0|2400/0/0|2400/0/0|
|outside|0/0/2400|13/11/2376|13/11/2376|15/9/2376|

Active vs passive mixture at 16 probes: +677 correct, -72 wrong, structured unique exact identification 99/100 vs 45/100. Random8 loses coverage; 50 errors, outside 9 errors. 24 probes further reduce errors but lower aggregate correct vs 16 active. More probes need not monotonically improve selective coverage. Synthetic priors favor tested structured family; no open-domain safety or calibration guarantee. No persistence, mobile latency, causal model, generalization to arbitrary exceptions, significance, noise or core changes. Zero LLM calls. Next: integrate learned exception regions with M6.1 archive, store verified residual evidence separately from original competence, test disappearance/return and audit reconstruction; consider adaptive query stopping using independent validation. 
