# M6.9 — Joint uncertainty and adaptive stopping

Implementation c5c3f25cc4e44d67cbfb696c275815d93159b429. Local execution Python 3.13.5, NumPy 2.3.5, OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1. Full canonical JSON SHA-256 1cbdfd8b3ccad82ec9944af8dbe64007bdcc72ce1049f2c2d2e640be79ea1358. M6.8 CI 48925080772 and structural regression 48925080790 passed.

768 independent episodes, 24 seeds for each of 8 M6.8 residual modes x 4 channel regimes. Each has a supplied archived competence, 24 distinct noisy triple-witness observations, 24 disjoint holdout labels, 16 unused inputs. Historical reference channels A/B each learned from 96 exactly verified error patterns, Dirichlet +1 smoothing. A independent error rates .04/.12/.30; B correlated first two common shock .25 with .03/.06 independent flips, third .10; C unknown correlated last two common shock .55 with .04/.07 independent flips, first .08. Switch uses A first 12 observations and B last 12. All arms receive identical observations and historical library; frozen only uses A. Joint model assumes a stationary A or B channel within each episode, with prior .8/.2. No C or mixed-channel hypothesis, no within-episode channel distribution learning. Structural hypotheses identical to M6.8: fixed masks and diffuse residual alternatives. Exact verification reveals the true label of a previously noisy observation; posterior weights updated by its conditional likelihood, with no double-counting of original witness likelihood.

Query selection: random order (passive), expected reduction of mean marginal variance of all 40 unobserved inputs (structure), expected reduction of variance of channel B indicator (source), combined utility structure+.1*source (joint). Both expected reductions equal squared posterior covariance divided by verified-label variance. Adaptive uses identical joint utility but stops if its maximum is below .0008, capped at eight verifications. Utility weights/stop threshold specified by designer, not learned; not optimized on test labels. No holdout labels or holdout membership used in query selection. Comparison uses retrospective confidence ranking to exact floor(.8*18432)=14745 predictions; ties sensitive to numerical backend. Fixed .95 is a separate online threshold, not calibrated safety guarantee.

| arm | exact checks | mean checks | matched80 C/W/A | fixed95 C/W/A | forced correct | mean log loss |
|---|---:|---:|---|---|---:|---:|
|frozen|6144|8|14090/655/3687|9706/258/8468|16777|.260403|
|passive|6144|8|14216/529/3687|11825/304/6303|16853|.235394|
|structure|6144|8|14271/474/3687|12219/290/5923|16942|.224854|
|source|6144|8|14236/509/3687|12296/324/5812|16865|.230764|
|joint|6144|8|14269/476/3687|12204/285/5943|16931|.224869|
|adaptive|1927|2.509115|14249/496/3687|12701/331/5400|16881|.230987|

Adaptive saves 4217/6144=68.64% of extra exact checks versus joint, +20 errors at matched coverage; joint and structure similar. It emits more at fixed95, but also more errors. No claim of computational savings or equal safety: posterior query selection itself has cost, not measured. Historical supervision (192 verified patterns per episode) and 24 noisy observations not counted in the additional checks saving.

Independently ranked subgroup matched80 errors (not additive):
| source regime | frozen | passive | structure | source | joint | adaptive |
|---|---:|---:|---:|---:|---:|---:|
| A |112|115|112|112|109|113|
| B |184|114|103|108|104|108|
| C |149|153|145|176|137|157|
| switch |178|149|116|111|124|128|

Mean adaptive B posterior: A .008536, B .945413, C .039431, switch .441798. C is falsely explained mostly as A, demonstrating misspecification. On outside24, adaptive 711 errors in 1843 separately ranked predictions, versus joint 716; no reliable inference of arbitrary exceptions. This is not a causal diagnosis or a learned inquiry policy, and no BDR integration or production changes. No LLM calls. No confidence intervals or hardware/cost measurement. Next M7.0: explicit unknown channel alternative and within-episode switching model, sparse verified feedback for novel-channel admission, evaluate matched budget and adaptive stopping on independent seeds; measure safety/cost before integrating.
