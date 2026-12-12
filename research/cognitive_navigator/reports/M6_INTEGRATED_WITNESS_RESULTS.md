# M6.0 Integrated temporal witness reliability and structural inference

Implementation bd6aeaa2f830a0431e5d76924ed3f9e6a2e61592. Actual local Python execution: 5.86 seconds for the complete benchmark, not a comparative latency measurement. Integer-only canonical JSON SHA-256 461219b1b2bfedc9be535f9346ea621111d738a0b0b820963d760025ed0c5cee. Prior M5.9 CI 48917993951 and structural gate 48917993530 passed; M5.8 structural gate 48917703386 also passed.

200 independent seeded episodes (40 per mode), 15 blocks per episode, five blocks per phase. 96 verified historical witness patterns in regime A. Source regimes AAA or ABA as M5.8; structural arity sequence 333, 343 or 353, with parity rules on randomly selected input roles reused on return. Five modes: stable AAA/333, source-only ABA/333, structure-only AAA/353, both ABA/353, novel ABA/343. Each block has 36 observed distinct six-bit vectors with three witnesses, 9 externally verified labels (every fourth observation after its reliability estimate), and 28 disjoint holdout vectors. Same evidence budget across arms. No future observations used in estimating the reliability at observation time. Structural posterior is rebuilt independently per block; no structural rule retention or autonomous inquiry in this pilot. Verified labels constrain structural inference exactly. Unverified observations use their time-specific joint witness likelihood. Known grammar integrates truth tables for all three- and four-input projections, unknown model assigns independent fair label to each distinct input. Prior masses .425/.425/.15 and confidence .95, unknown alarm .5. No regime or arity given to learner. Reliability arms frozen, recent16, M5.8 fixed-share, M5.9 archived regime mixture with admission checks. Historical error patterns externally verified. Witness errors independent across time conditional on regime, not necessarily within a witness triple.

| Arm | correct | wrong | abstain | forced correct | unknown alarms | mean log loss |
|---|---:|---:|---:|---:|---:|---:|
|frozen|60121|50|23829|71258|780|.196037|
|recent16|61357|10|22633|74277|445|.152775|
|fixed_share|64602|8|19390|74624|453|.138532|
|archive|64588|6|19406|74739|451|.137912|

84000 holdout predictions and 3000 block decisions per arm. Archive selective accuracy 64588/64594, coverage 64594/84000. Archive slightly worse correct count than fixed-share (-14), fewer errors (-2), better forced accuracy (+115) and log loss. No statistical dominance claim.

Middle phase (200 blocks, 5600 predictions per arm). Entries correct/wrong/abstain; unknown alarms after semicolon.
| mode | frozen | recent16 | fixed_share | archive |
|---|---|---|---|---|
|stable|5517/0/83;0|5342/0/258;0|5494/0/106;0|5495/0/105;0|
|source|14/26/5560;194|3716/0/1884;18|3582/0/2018;28|3595/0/2005;26|
|structure|0/0/5600;200|0/0/5600;200|0/0/5600;200|0/0/5600;200|
|both|24/22/5554;189|3/6/5591;187|4/8/5588;190|3/6/5591;190|
|novel|0/0/5600;197|2304/0/3296;20|2122/0/3478;32|2119/0/3481;32|

Outside grammar blocks = 400. Archive detected 390/400, false alarms 61/2600 in-grammar blocks. Frozen detected 389/400, false alarms 391/2600. Archive's six errors are all in outside-grammar simultaneous-shift phase. Selective performance on outside tasks remains inadequate, despite low coverage. Archive alarm count does not constitute explicit causal classification of source-vs-structure shifts; regime adaptation reduces false unknown alarms. No verified source-shift classifier, noisy verification, persistent structural memory, BDR integration, active query selection, generalization to arbitrary outside functions or physical robot. No LLM calls and no core changes. Holdout distinct within block only, may recur across blocks; the structural learner discards previous block hypotheses. Next M6.1: explicit prequential source-drift and structural-change discriminators, benchmark matched verification budgets, then persist validated rule hypotheses and test return without relearning. CI validates integer digest excluding floating logloss.
