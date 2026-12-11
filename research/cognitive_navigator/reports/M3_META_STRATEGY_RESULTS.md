# M3.8 Adaptive strategy weighting — synthetic pilot

Implementation bd00b9c0476d0a98ec57df379db0d8856b4a3443. Python 3 local execution succeeded. Canonical SHA-256 cd5c3df1fb30b5457ae9e8f65cd37692238c665b5484a69f8b72dd372e3ce243.

160 seeded episodes (40 per condition), new seed family compared with M3.7. Four fixed experts: archived A, archived B, cumulative, recent (16 labeled examples). Two historical batches of 96 verified observations each. Five independent binary sources, 10% missingness. Feedback every fourth step after all predictions, 9688 online labeled examples per updating arm. All predictions forced at probability >=0.5; no abstention. Mixture weights updated by predictive likelihood followed by fixed-share redistribution (0.08). No true regime or change time supplied to learner. Oracle knows current sensor error rates, is not deployable. No provider calls.

Correct counts out of 5120 per condition (1280 for return32):
| Condition | Archive A | Archive B | Cumulative | Recent | Uniform | Adaptive | Oracle |
|---|---:|---:|---:|---:|---:|---:|---:|
| Return | 4855 | 2916 | 4339 | 4441 | 4503 | 4726 | 4862 |
| Novel | 2350 | 2839 | 2975 | 4487 | 3386 | 4348 | 4855 |
| Gradual | 4301 | 3168 | 4210 | 4381 | 4416 | 4547 | 4699 |
| Stable | 2902 | 4865 | 4641 | 4809 | 4779 | 4842 | 4874 |
| Return32 subset | 1215 | 737 | 1062 | 885 | 980 | 1098 | 1215 |

Adaptive total 18463/20480, 2017 errors; recent 18118/20480, 2362 errors; relative error reduction 345/2362 = 14.61%. Uniform mixture 17084/20480. Adaptive does not dominate each fixed expert: recent wins in novel environment, archived A wins return, archived B wins stable. Early return32 improves relative to recent and cumulative, not relative to archive A. Adaptive Brier by condition return .05952095, novel .10899657, gradual .08167774, stable .04325613. Mean weights in order archive A/B/cumulative/recent: return [.47543938,.11378189,.21175447,.19902426]; novel [.10415977,.16989092,.10828052,.61766878]; gradual [.34372359,.19736425,.23838611,.22052605]; stable [.07723054,.45069058,.18987741,.28220148]. Brier and all exact metrics emitted in canonical output.

Limitations: synthetic known expert set, equal historical grouping supplied externally, independent binary source errors, sparse but perfect reference feedback, no costs for running all experts, no uncertainty calibration or abstention, no confidence intervals, fixed hyperparameters not independently tuned, no autonomous expert creation, no real-world generalization, no BDR persistence. Not a direct paired comparison against M3.7 hard recall (different seeds and arms). This is adaptive expert weighting, not proof of general metacognition. Prior M3.7 CI and structural gate passed (48863756416, 48863756338). Next: autonomous discovery/admission of new regimes, paired hard-recall baseline, selective prediction, native BDR cold restart, equal computation budget. Core/RC4 unchanged.
