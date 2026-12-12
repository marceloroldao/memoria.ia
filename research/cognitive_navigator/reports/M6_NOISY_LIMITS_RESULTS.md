# M6.8 — Noisy witness inference and regional risk

Implementation 9728a93c029249df9ac5e171912fca4c2144c879. Executed in the local container with Python 3.13.5, canonical result SHA-256 62ccdc97eae4a79e382dc22e29ed032244a0a0ab92d9160708197f63669dd789. M6.7 CI 48924709936 and structural gate 48924709859 passed.

## Design
420 calibration episodes (20 per 7 residual modes and 3 source regimes), 720 independently seeded test episodes (30 per 8 modes and 3 regimes). Test includes unseen4 (archive XOR four arbitrary cells), absent in calibration. Historical archived eight-cell region is supplied to every arm, not learned or admitted in this pilot. Each episode provides 64 externally verified historical witness error patterns; current block contains 24 distinct random queried inputs with three potentially incorrect witnesses per input, plus 24 disjoint clean evaluation inputs. Remaining 16 inputs unused. Same evidence across arms. Independent errors .04/.12/.30; correlated first two share a .25 common shock plus independent .03/.06 flips, third .10; shift calibrates on independent and tests correlated. Shock independent across observations. No current verified feedback updates. All models use identical residual prior: stable .12, global .08, exact archive .25, 160 regional masks .20, 192 archive XOR edge modifications .15, remaining .20 independent diffuse alternatives (various densities relative to zero or archive). Exact fixed masks and diffuse independent residuals are integrated by likelihood; predictions only evaluated at unobserved inputs. Hard majority treats majority labels as certain; soft independent estimates smoothed individual error rates from history; soft joint estimates smoothed eight-pattern probabilities. Regional risk does not change joint predicted label. It estimates error probability on separate calibration data using confidence bucket, Hamming distance <=1 to any majority observation contradicting archive, and independent/joint disagreement (label or absolute probability difference >=.15). Local empirical error shrunk towards coarse confidence bucket with 20 pseudo-observations. No actual spatial/semantic generalization claim; binary Hamming region is predefined. 10,080 calibration labels and 17,280 test labels. No test labels used for tuning.

## Results
Counts correct/wrong/abstain:
| arm | nominal .95 score | matched 80% | matched 60% | forced correct |
|---|---|---|---|---:|
|hard majority|1891/64/15325|12452/1372/3456|9690/678/6912|13467|
|soft independent|7594/208/9478|12936/888/3456|9945/423/6912|15087|
|soft joint|8868/277/8135|13031/793/3456|9992/376/6912|15376|
|regional risk|6643/166/10471|13047/777/3456|9995/373/6912|15376|

At matched 80% regional reduces wrong by 595 vs hard majority (43.37%) and 16 vs joint (2.02%); at matched 60% reduces wrong by 3 vs joint. Fixed .95 score is not equivalent between posterior confidence and calibrated risk, and coverages differ. Regional risk is only a ranking/abstention mechanism; no improvement in forced correctness over joint. Matched coverage is retrospective ranking without outcome labels and with stable input-order tie breaking, not an online policy. Coarse bin ties may affect results. The following are independently ranked within each subgroup, not additive contributions to the global ranking.

| regime (4608 emitted per arm) | hard wrong | independent wrong | joint wrong | regional wrong |
|---|---:|---:|---:|---:|
| independent |281|169|153|155|
| correlated |528|197|183|180|
| shift |516|508|438|399|

| mode (1728 emitted per arm) | hard wrong | independent wrong | joint wrong | regional wrong |
|---|---:|---:|---:|---:|
| stable |16|5|0|16|
| recall |45|9|9|7|
| edge |87|62|56|56|
| random2 |105|81|67|73|
| random8 |242|263|266|271|
| outside24 |647|658|658|652|
| global |1536|96|0|0|
| unseen4 |152|124|124|124|

Global inversion hard majority has low confidence and severe tie-order sensitivity; not evidence of general failure on global inversion at fixed threshold. Arbitrary residuals remain poorly predictable, even with better witness inference; region scoring does not consistently improve subgroups. No confidence intervals, calibrated coverage guarantee, model selection proof, noisy historical verification, active verification, archive admission, BDR storage or real-world test. The initial historical verification remains exact; the current observations are noisy. Do not promote regional ranking over joint as default without replicated seeds and uncertainty intervals. Zero LLM calls, no core changes.

Next M6.9: adaptive acquisition of independent verification, discriminate reliability drift vs structural change using repeated witness observations and sparse trusted feedback. Compare fixed versus adaptive verification budgets and region-risk baseline at matched coverage. Keep original archive immutable; test acquisition and admission separately.
