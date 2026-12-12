# M5.6 Symbolic model expansion and witness diagnostics

Implementation c4943173ca924f78435a3361efccca38148722bf. Executed locally in Python; canonical JSON SHA-256 c2bf1670270ee04af46a78403e07955ef9aadc017e5d744a4e3f789ba8ca1557. Prior M5.5 CI 48910783316 and structural gate 48910783222 passed.

480 scenarios (80 seeds per target category and noise condition), each replayed under random and diagnostic query selection: 960 policy episodes. Six binary inputs. Known targets three essential inputs (parity or XOR of conjunction); novel four inputs (parity or XOR with conjunction); outside five-input parity only. 24 initial observations, 12 fresh queries from a pool of 20, 20 fixed disjoint held-out vectors. Clean condition exact labels; noisy condition two initial flips, then majority of three independent 10% flip witnesses per fresh query, pre-generated for each vector. Shared witness realization and fixture across policies. Total mismatch allowance three, fixed by designer, not learned; can be exceeded. No held-out labels used for selection. Diagnostic policy evaluates both 3- and 4-input spaces to maximize disagreement of projection votes, then ambiguity; this is not a computation-saving lazy expansion policy.

Symbolic feasibility represents all Boolean truth tables for each 3- or 4-input projection via separable cell mismatch costs, including functions of fewer inputs. A possible cell value is retained iff minimum total mismatch with that cell fixed is <=3. No exhaustive four-input truth-table enumeration. Codec gate compares projected feasible values to exhaustive enumeration for 24 random 3-input cases. Prediction requires unanimous feasible output. Conditional4 uses base consensus if any base family survives, otherwise expanded; always4 uses expanded consensus throughout.

Counts correct/wrong/abstain (1600 per row per arm):
| target/noise/query | fixed3 | conditional4 | always4 |
|---|---|---|---|
|known clean random|1049/0/551|1049/0/551|0/0/1600|
|known clean diagnostic|779/0/821|779/0/821|0/0/1600|
|known noisy random|1444/0/156|1469/2/129|462/2/1136|
|known noisy diagnostic|1297/0/303|1326/3/271|528/3/1069|
|novel clean random|10/10/1580|10/10/1580|0/0/1600|
|novel clean diagnostic|23/16/1561|23/16/1561|0/0/1600|
|novel noisy random|25/12/1563|842/15/743|822/3/775|
|novel noisy diagnostic|12/8/1580|900/9/691|891/1/708|
|outside clean or noisy, either policy (each row)|0/0/1600|0/0/1600|0/0/1600|

Base rejection for novel: random clean/noisy 79/78 out of 80, diagnostic 78/79. Both policies reject all 160 outside scenarios even in expanded space. Known false base rejections noisy random/diagnostic 4/3, clean 0. Total mismatch budget exceeded in noisy known random/diagnostic 4/3 episodes; novel 5/5; outside 5/3. Expanded space is not guaranteed to detect arbitrary out-of-grammar functions; five-input parity particularly hard to approximate. Under in-grammar target and satisfied error bound, always4 zero incorrect predictions by construction. Conditional4 can err even within bound if smaller space happens to survive. Diagnostic queries help noisy novel coverage, hurt known coverage; no universal benefit. Most important negative result: always4 abstains on ALL clean held-out predictions because fixed slack three remains unused and any four-input projection cell containing a held-out vector has at most three observed distinct vectors, allowing alternative outputs. More noise can paradoxically yield more confident predictions by consuming slack. Do not interpret this as noise improving knowledge. No timing, statistical uncertainty, real-world, correlated noise, source reliability learning, BDR persistence or missing-feature tests. No LLM, core unchanged.

Next M5.7: model uncertainty in witness reliability and error allowance rather than treating fixed maximum errors as unused capacity. Compare independent repeat verification, per-witness likelihood, complexity-aware model weights, and abstention calibrated on separate seeds; include varied outside functions and correlated witness failures. No production promotion.
