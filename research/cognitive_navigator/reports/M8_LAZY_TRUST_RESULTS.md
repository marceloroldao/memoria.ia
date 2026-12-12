# M8.1 — Exact lazy replay results

Verified [CI 48990449505](https://github.com/marceloroldao/memoria.ia/actions/runs/48990449505), job 150683515555, structural gate 48990449377. Replay audit 256 cases, 831 checks. 192 trajectories, 9216 blocks, 221184 held-out queries per arm, 1105920 across arms, zero provider calls.

| arm | checks | forced correct | answered .95 | wrong .95 | replay blocks | inference CPU seconds |
|---|---:|---:|---:|---:|---:|---:|
| expanded | 30592 | 200630 | 154594 | 4928 | 0 | 81.6274 |
| learned | 30645 | 200785 | 155079 | 4937 | 0 | 84.4032 |
| full | 30645 | 200785 | 153019 | 4821 | 9216 | 158.7732 |
| lazy | 30645 | 200785 | 153019 | 4821 | 1211 | 95.1336 |
| selective | 30645 | 200785 | 153318 | 4827 | 853 | 92.2259 |

Lazy skipped 7685 archive-empty and 320 no-candidate blocks: 8005/9216 (86.85%). Exact per-query emission parity at fixed .95 threshold, by assertion across every block; no extra labels. CPU reduction 40.08% relative to full, but +16.55% versus expanded. Selective added 299 answers, including 6 wrong, relative to full; not an exact optimization. Lazy vs expanded: -107 wrong, -1575 answered, +53 checks. Paired descriptive intervals wrong/all [-.00075955,-.00023499], coverage [-.00942699,-.00500466], selective risk [-.00070611,-.00004392], labels/trajectory [-.38542,.953125]. No demonstrated general cost/quality superiority. Fixed threshold only, not probability equivalence or matched coverage. Timing excludes storage, scheduling, calibration bookkeeping and actual witness latency.

| family | full replays | lazy replays | selective replays | expanded wrong .95 | lazy wrong .95 |
|---|---:|---:|---:|---:|---:|
| original | 3072 | 655 | 484 | 1489 | 1394 |
| independent | 3072 | 360 | 243 | 1330 | 1336 |
| bursty | 3072 | 196 | 126 | 2109 | 2091 |

Independent-family selective risk worsens vs expanded; no general superiority. Adopt exact lazy only as experimental reference, reject aggressive policy as default. Next M8.2: specialize same-witness replay to eliminate unused verification-utility computation, preserving entire posterior and trace (not only threshold). Validate independently, benchmark fresh seeds and actual CPU. No stable core or BDR change.
