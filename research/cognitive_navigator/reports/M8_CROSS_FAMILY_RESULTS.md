# M8.0 — Frozen cross-family results

Verified [CI 48987002718](https://github.com/marceloroldao/memoria.ia/actions/runs/48987002718), job 150672677073, structural gate 48987002588: success. Head b4d85b97f4cc2a12f9ee51620f3a95c942c86f7b. Replay audit 256 cases, 831 checks. 192 trajectories, 9216 blocks, 221184 predictions per arm, 1105920 across arms, zero provider calls, 36864 common history labels, 2877 reused, 80 admissions and 150 learned/replay direction disagreements.

| arm | checks | forced correct | answered .95 | wrong .95 | matched65 wrong / 143616 | CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| expanded | 30761 | 200028 | 154235 | 5179 | 12577 | 112.125 |
| learned | 30722 | 200054 | 154650 | 5209 | 12548 | 114.412 |
| replay | 30722 | 199928 | 152445 | 5087 | 12541 | 217.032 |
| guard | 30722 | 200054 | 152278 | 5077 | 12536 | 217.292 |
| blend | 30722 | 200063 | 152988 | 5117 | 12544 | 217.068 |

Guard vs expanded: -102 wrong at .95, -1957 answered, -39 checks; paired intervals wrong/all [-.00072338,-.00020345], coverage [-.0114979,-.0064921], matched65 risk [-.00056418,.00002089], forced accuracy [-.00023058,.00046115], cost/trajectory [-.88542,.47917]. No established equal-coverage advantage vs expanded. Guard vs learned matched65 risk interval [-.00016015,-.00000696], very small benefit; Brier worsens [.00010153,.00050204]. Learned vs expanded overall cost, forced accuracy and wrong/all intervals span zero.

| family | expanded checks | learned checks | expanded forced | learned forced | expanded wrong .95 | guard wrong .95 | expanded matched65 wrong | guard matched65 wrong |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| original | 11771 | 11618 | 67560 | 67559 | 1462 | 1403 | 3956 | 3941 |
| independent | 8278 | 8306 | 67557 | 67535 | 1377 | 1362 | 4040 | 4032 |
| bursty | 10712 | 10798 | 64911 | 64960 | 2340 | 2312 | 4581 | 4563 |

Bursty learned vs expanded improves forced accuracy [.0002848,.0010444], Brier [-.0013379,-.0004695], logloss [-.0065034,-.0009829], but adds checks. Original recurring saves 212 checks (3209->2997), independent recurring is identical, bursty recurring adds 19. No universal gain; history calibrated separately in each family, not cross-domain archive transfer. Only two seeds per stratum, descriptive exploratory intervals without multiplicity correction.

CPU mean per block expanded 12.17 ms, learned 12.41 ms, guard 23.58 ms. Guard +93.8% vs expanded, +89.9% vs learned. Timing excludes admission/scheduling/storage/verification latency and uses fixed execution order on CI. Not a deployment benchmark.

Next M8.1: exact lazy replay with archive-empty identity bypass and a selective guard using only learned confidence near the operating threshold. Evaluate decisions against full guard, include costs of actual executed paths, and audit no replay when archive empty and no additional witnesses. No stable core or BDR change.
