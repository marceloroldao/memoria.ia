# M5.1 Active role transfer under equal target query budgets

Implementation 2a97a0a5802dea64fdcc7f5b1850f19bb92c191d. Local Python standard-library execution completed successfully. Prior M5.0 synthetic CI 48906431974 passed; prior structural gate 48906431862 was still running when first checked.

Ten essential binary Boolean source truth tables, supplied as historical knowledge, 112 possible target functions (constant, unary, essential binary) over five binary inputs. Two seeded permutations for each source-target pair: 2240 episodes, 280 related and 1960 unrelated, defined by source table equivalence under input-role permutation. Per episode four initial labeled target vectors, four queries from a separate 12-vector pool, 16 fixed disjoint held-out vectors. Each arm receives exactly eight target labels. Active wide ranks queries by variance of predictions over all surviving hypotheses. Transfer-directed ranks first by absolute difference between mean predictions of compatible and incompatible families, then by full-set variance. Random arms use the seeded pool order. Conservative prediction requires unanimity across the full surviving grammar; unsafe prediction uses only the compatible subset when nonempty. Teacher labels exact and target is guaranteed in grammar.

| arm | related correct/wrong/abstain | unrelated correct/wrong/abstain | combined correct/wrong/abstain |
|---|---|---|---|
| random_safe | 3259/0/1221 | 22092/0/9268 | 25351/0/10489 |
| random_unsafe | 3977/0/503 | 22431/919/8010 | 26408/919/8513 |
| active_safe | 4383/0/97 | 30611/0/749 | 34994/0/846 |
| transfer_active_safe | 4095/0/385 | 30128/0/1232 | 34223/0/1617 |
| transfer_active_unsafe | 4201/0/279 | 30143/119/1098 | 34344/119/1377 |

35840 held-out evaluations per arm. Active wide identified unique target in 2109/2240 episodes versus 2004/2240 for transfer-directed. Unrelated source rejected 1949/1960 wide versus 1942/1960 transfer-directed, and 1782/1960 random. Conservative arms had no errors by construction under the complete noiseless grammar assumption, not a general safety guarantee. Active transfer reduced unsafe errors from 919 to 119 but did not eliminate them. Wide active inquiry beats transfer-first prioritization in both strata. No LLM calls, no core changes. This negative result must be preserved. No independent tuning, statistical confidence intervals, noisy labels, open-world targets, BDR integration or equal computation cost measurement. Historical source tables supplied, not learned in this benchmark. Transfer guidance did not reduce the grammar evaluated. Next: compare broad-first tie-breaking and calibrated mixture priors, using separate seeds and larger hypothesis spaces; measure computation and target query budgets, test outside grammar and noisy feedback. Do not promote unsafe prediction to production.
