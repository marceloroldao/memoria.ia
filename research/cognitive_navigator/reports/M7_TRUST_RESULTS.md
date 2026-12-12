# M7.9 — Same-witness trust envelope results

Verified corrected [CI 48980591660](https://github.com/marceloroldao/memoria.ia/actions/runs/48980591660), job 150652275339; structural gate 48980591634 passed. Head 6dec97fc62438c00ca1dfdeac181119de1bcb69e. Regression audit: 256 cases, 831 trace checks, 185 nonempty traces, 119 audit disagreements, zero provider calls. Original failed run retained in incident report.

128 trajectories, 6144 blocks, 147456 heldout predictions per output arm (737280 total). Passive learner reused 3410 exact witnesses and admitted 95 models. Learned/replay disagreements 88 across predictions.

| arm | checks | forced correct | answered .95 | wrong .95 | matched65 answered | matched65 wrong | Brier sum | logloss sum |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| expanded | 23736 | 135192 | 103883 | 2866 | 95744 | 8068 | 9741.0741 | 34402.0144 |
| learned | 23597 | 135106 | 104465 | 3028 | 95744 | 8054 | 9834.2982 | 34952.3949 |
| replay | 23597 | 135056 | 101809 | 2804 | 95744 | 8036 | 9864.2455 | 34830.5206 |
| guard | 23597 | 135106 | 101504 | 2786 | 95744 | 8026 | 9848.1003 | 34763.3522 |
| blend | 23597 | 135110 | 102488 | 2841 | 95744 | 8031 | 9826.1655 | 34731.3211 |

Guard vs learned: -242 wrong and -2961 answered at .95, same checks and forced direction by construction. Paired bootstrap 95% descriptive intervals wrong/all [-.002516,-.000895], coverage [-.024319,-.015814]. Guard vs expanded: -80 wrong, -2379 answered, -139 checks; wrong/all [-.001004,-.000054], coverage [-.020067,-.012166], Brier [.000130,.001423], logloss [.000464,.004687] (worse). Blend vs expanded: wrong/all [-.000658,.000305], coverage [-.013028,-.006002]. Matched65 is retrospective per-trajectory ranking; descriptive error counts only, not a prospective equal-coverage policy or noninferiority evidence. Aggregate matched65 errors can exceed nominal .95 errors because some trajectories have less than 65% coverage at .95. All five policies identical in stable scenario. Learned vs expanded recurring checks 6087 vs 6213, forced 33785 vs 33772; no universal advantage.

Important: same-witness replay uses no extra exact labels but additional computation. The guard reduces wrong answers partly by suppressing answers; no proof of improved reasoning or globally calibrated probabilities. No deployment promotion. M8.0 will freeze the policies and test distribution shifts outside the original synthetic regime generator, adding paired matched-coverage uncertainty, prospective operating thresholds and timing. No BDR integration until cross-family evidence warrants it.
