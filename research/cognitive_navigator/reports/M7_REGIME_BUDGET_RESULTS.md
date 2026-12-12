# M7.1 — Prospective budgeted regime discovery (pilot)

Verified head 6fbb2a8803c1f3811724b89071b52aef1d3e2a9e; [benchmark CI 48926955076](https://github.com/marceloroldao/memoria.ia/actions/runs/48926955076), job 150479666494, and [isolated structural gate 48926954696](https://github.com/marceloroldao/memoria.ia/actions/runs/48926954696) passed. Zero core changes and provider calls.

128 trajectories, 1,152 blocks, 27,648 held-out predictions per arm. Shared 24,576 historical exact labels excluded from the incremental totals. Baseline has 8 direct checks/block and zero extra calibration. Other arms use expanded bank and adaptive direct checks. Fixed calibrates each block; triggered requests 32 independent exact labels if unknown posterior >= .35, cap 96/trajectory; triggered_audit adds every third block. Independent 16/16 fit/challenge; no current-block use of new candidates. Switch cuts 9/15 outside template cuts 6/12/18; detection is not localization.

| arm | direct | calibration | total | matched80 C/W/A | fixed95 C/W/A | forced correct |
|---|---:|---:|---:|---|---|---:|
| baseline | 9216 | 0 | 9216 | 21394/724/5530 | 18391/435/8822 | 25339 |
| fixed | 2840 | 36864 | 39704 | 21365/753/5530 | 19360/514/7774 | 25375 |
| triggered | 3027 | 3712 | 6739 | 21366/752/5530 | 19259/505/7884 | 25376 |
| triggered_audit | 3048 | 12288 | 15336 | 21367/751/5530 | 19240/504/7904 | 25374 |

Triggered saves 2477/9216 incremental labels (26.88%), or 2477/33792 (7.33%) including initial history. Against fixed calibration saves 32965/39704 (83.03%). At matched80 (retrospective, not deployable threshold), triggered incurs 28 extra errors vs baseline (0.127 percentage points); at prospective fixed95 coverage is higher but error count rises 435 to 505. No superiority or noninferiority established without paired uncertainty bounds. Calibration labels and direct checks assumed equal cost.

Triggered requests 116, accepts 106 (not necessarily distinct true regimes), rejects 10. No requests or admissions across 576 stable control blocks; fixed and periodic audit each admit 2 there. Novelty alarms on first C 37/64, second C 55/64, return C 60/64, first D 42/64, second D 49/64; switch 46/64. Novelty is aggregate unknown/archived mass, not exact regime identification. Some stable blocks trigger false switch alarms. Fixed detects second D 61/64 and admits more candidates. The pilot uses supplied structural hypotheses and supervised independent error samples; no real-world or persistent BDR test. Direct stopping confounds comparison with baseline. M7.2 must isolate adaptive stopping, expanded hypotheses and archive admission with matched acquisition controls; report per-trajectory uncertainty and fixed prospective metrics. No promotion to default.
