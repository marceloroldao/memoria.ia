# M3.2 Multivariate context challenge — synthetic experiment

Implementation d91f5f02c674b01747057c6aa4622b7d3f7ca579. Local Python execution succeeded. Canonical SHA-256 afe9137b4c8a848f24f09a8652f51fe008db442ac452410effdcb712d6ed045a.

60 episodes (6 pairs among four candidate physical features × all 10 essential two-input Boolean tables). Grammar: 112 candidates including constants, unary and binary operators over five features. Each episode has 16 training observations, 16 separate challenge observations and 16 evaluation observations. Decoy perfectly predicts training target, is inverted during challenge, and is corrupted on half the evaluation rows. Challenge is used to filter hypotheses, not to estimate accuracy.

| Strategy | Correct | Wrong | Abstain |
|---|---:|---:|---:|
| First consistent hypothesis | 480 | 480 | 0 |
| Training consensus | 480 | 0 | 480 |
| After challenge | 960 | 0 | 0 |
| One relevant sensor absent | 384 | 0 | 576 |
| Both absent | 0 | 0 | 960 |

Conflict with identical fully observed input and opposite outcomes yields no hypothesis. Malformed prediction input rejected. Missing-feature inference enumerates all completions and requires consensus. No LLM calls. Prior M3 hidden context pilot CI and structural gate passed: runs 48849713456 and 48849713081.

Limitations: exhaustive synthetic factorial data, known bounded Boolean grammar, challenge schedule deliberately reverses decoy, first-fit baseline deliberately enumerates decoy first, no active sensor acquisition comparison in this experiment. Holdout is a different decoy regime, not unseen feature vectors: the union of training and challenge spans all five-bit combinations. Relevant sensors are noiseless; only the decoy is corrupted. No claim of causal discovery or real-world generalization. Native BDR evidence snapshot and admission reconstruction implemented separately (64fe50e06be50c56d8d67dc81a99f514fd862af3); native execution pending CI at report creation. Its holdout replay from the admitted table is a consistency check only. Production core and RC4 untouched. Next: sparse disjoint feature patterns, noisy relevant sensors, uncertainty calibration and budgeted feature acquisition.
