# M3.9 Autonomous admission of regime experts — synthetic pilot

Implementation 651e179a1943cb9140002f34981289328bb5ab09. Executed in local Python container; canonical SHA-256 74d31c9cda3b5ecf17c1b9aa041784508b752329dedc3a7be0eb87cf9be2bd95.

160 seeded episodes (40 per condition), 960 steps each, first 160 unscored, 128,000 scored predictions per arm. Five independent binary sources with 10% missingness. Two historical batches of 96 trusted observations each. All policies get the same 240 online labels per episode (one every four steps, after prediction). Fixed and growing library both have identical adaptive weight update and recent expert; growing additionally fits candidates on 24 feedback observations, evaluates on 16 later observations, admits if mean log-loss improvement >= .04 over its current mixture and mean absolute rate distance >= .12 from every archived expert. At most four new experts per episode. Candidate proposals are periodic, not triggered by autonomous novelty detection. No hidden regime identity, true rates, or transition time supplied to learners. Oracle knows true rates. All predictions forced, no abstention. No LLM calls.

Correct/wrong counts per condition (32,000 per arm):
| Condition | Fixed | Growing | Recent | Oracle |
|---|---:|---:|---:|---:|
| Stable | 30226/1774 | 30226/1774 | 29938/2062 | 30391/1609 |
| Return | 30087/1913 | 30087/1913 | 29589/2411 | 30377/1623 |
| Novel | 29378/2622 | 29636/2364 | 29618/2382 | 30378/1622 |
| Novel return | 29201/2799 | 29546/2454 | 29241/2759 | 30497/1503 |
| First 64 steps of novel return (subset; 2560 per arm) | 2098/462 | 2305/255 | 2156/404 | 2452/108 |

86 of 960 candidates admitted (46 novel, 40 novel return), 874 rejected. Zero admissions in stable and familiar-return controls (80 episodes). 40/40 novel and 36/40 novel-return episodes had at least one admission. Early novel-return relative error reduction versus fixed library: 207/462 = 44.805%; versus recent: 149/404 = 36.881%. Early Brier: fixed .13256789, growing .07547939, recent .11653984, oracle .03298495. All exact metrics printed by code. Novel full-phase Brier of growing (.05839817) is worse than recent (.055203), despite marginally more correct predictions. No universal dominance.

Limitations: synthetic stationary regimes with abrupt switches, independent sensor errors, reliable sparse labels, fixed sensor-fusion model family, candidate thresholds chosen for pilot, no held-out hyperparameter tuning or confidence intervals. Admissions are frozen parameterized experts, not invention of arbitrary algorithms or general skills. More computation for growing library; no equal compute-budget comparison. No native BDR persistence or cold restart, no production use. No autonomous novelty trigger yet. Prior M3.8 CI and structural gate passed (48865174192, 48865174050). Core/RC4 untouched. Next: native evidence-backed BDR persistence and deterministic cold restart; validate no false admissions under correlated failures and compare budget-matched controls.
