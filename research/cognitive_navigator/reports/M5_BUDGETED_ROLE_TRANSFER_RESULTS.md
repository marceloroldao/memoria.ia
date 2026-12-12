# M5.2 Budgeted role transfer — measured synthetic experiment

Implementation 6873843260d3de8a67a9505c6d0cc21d3849ce33. Local Python standard library execution succeeded on the exact benchmark source. Prior M5.1 CI 48906680382 and structural gate 48906680290 passed.

Grammar: 4524 Boolean functions with at most three essential inputs among six binary variables. 240 seeded episodes, 120 related and 120 unrelated. Related targets drawn from the three-role permutations of a supplied historical source table, unrelated targets from its complement. Four initial target labels, six active queries from 32 available vectors, 28 disjoint holdout vectors. All arms filter the full hypothesis set exactly and predict only on full consensus. Wide scores all survivors, uniform32 scores up to 32 sampled survivors, memory32 reserves up to 16 of 32 sample slots for source-compatible survivors. Shared precomputed exact bit masks; teacher labels noiseless, target guaranteed in grammar.

| Stratum | Arm | Correct | Wrong | Abstain | Logical scoring votes | Unique identification |
|---|---|---:|---:|---:|---:|---:|
| related | wide |1556|0|1804|2316629|1|
| related | uniform32 |1706|0|1654|560532|2|
| related | memory32 |1821|0|1539|546873|0|
| unrelated | wide |1572|0|1788|2552235|0|
| unrelated | uniform32 |1616|0|1744|571064|0|
| unrelated | memory32 |1583|0|1777|573109|0|

Totals: wide 3128 correct / 3592 abstain / 4868864 votes; uniform32 3322 /3398 /1131596; memory32 3404 /3316 /1119982. Memory32 reduces logical votes by 77.00% and increases correct answers by 8.82% versus wide. Against equal cap uniform32 it adds 82 correct (2.47% relative), with +115 related and -33 unrelated. Coverage remains limited (50.65% memory32). No wrong outputs because the true hypothesis is in the noiseless grammar; no guarantee outside it. Unique identification rare. No statistical significance claim; no independent parameter tuning. All source tables supplied, not acquired in this benchmark. Balanced related/unrelated mixture artificial. Scoring votes count logical hypothesis-vector contributions only, excluding offline mask generation, membership enumeration, sampling, exact full-set filtering, consensus and other overhead. Bitset popcount may make wide cheaper in actual runtime; no time or RSS improvement claim. No BDR or core changes, no LLM calls. Next: end-to-end timing and memory, preprocessing amortization, larger grammar and open-world/noisy control; adaptive allocation between uniform and prior-compatible samples, independent seeds and matched target evidence budgets.
