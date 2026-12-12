# M7.3 — Long-horizon amortization results

Verified [CI 48928038068](https://github.com/marceloroldao/memoria.ia/actions/runs/48928038068), job 150483217712; isolated structural gate 48928038043 passed. Head 0871852c8650032888922eb1a7566d6c51f7b64f. 96 trajectories, 4608 blocks, 110592 holdout predictions per arm, zero provider calls. Common historical labels: 18432.

| scenario | adaptive total | expanded total | learn direct | learn calibration | learn total | expanded forced correct | learn forced correct | expanded fixed95 wrong | learn fixed95 wrong |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| stable | 2025 | 2855 | 2855 | 0 | 2855 | 33893 | 33893 | 608 | 608 |
| recurring | 4283 | 6259 | 4420 | 2176 | 6596 | 33739 | 33800 | 715 | 719 |
| churn | 4586 | 7439 | 7021 | 3072 | 10093 | 33768 | 33609 | 800 | 1002 |
| all | 10894 | 16553 | 14296 | 5248 | 19544 | 101400 | 101302 | 2123 | 2329 |

No measured sustained cost break-even against adaptive or expanded. Stable has no acquisition. Recurring direct savings 1839/2176 = 84.51% recovered; remaining 337. Cumulative excess vs expanded at blocks 6/12/24/36/48: 928/1747/1354/856/337. At horizon, paired 95% bootstrap intervals learn-expanded labels/trajectory [3.4375,18.0625], forced accuracy [-.00084161,.00561591], coverage [.01426799,.03239068], wrong/all [-.00217014,.00211589]. Churn: labels/trajectory [78.3125,87.28203], forced accuracy [-.00797526,-.00111152], wrong/all [.00287408,.00813870]. All: labels/trajectory [28.53099,34.03151], forced accuracy [-.00248684,.00079572], wrong/all [.00075051,.00299298]. Thus no claim of overall quality or cost superiority; archive may harm under churn. Matched sham pays same 5248 labels and discards them; not a deployment comparator.

Next: evaluate recurrence-gated admission and smaller calibration batches factorially against unchanged baselines, with fresh seeds. Recurrence proxy must use only observable evidence, not generator regime labels, and be evaluated under churn. No BDR integration or default promotion yet.
