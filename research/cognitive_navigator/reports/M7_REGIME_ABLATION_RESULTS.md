# M7.2 — Matched acquisition ablation results

CI [48927297684](https://github.com/marceloroldao/memoria.ia/actions/runs/48927297684), job 150480807879, structural gate 48927297693: success. Head cd6d0bd5b68dc389fd09ca8c65792bcf4c80a27b. 192 trajectories, 1728 blocks, 41472 predictions/arm, 36864 common historical labels, zero provider calls.

| arm | direct | calibration | total | fixed95 correct/wrong/answered | forced correct | matched80 correct/wrong |
|---|---:|---:|---:|---|---:|---|
| fixed | 13824 | 0 | 13824 | 26771/613/27384 | 37880 | 31993/1184 |
| adaptive | 3752 | 0 | 3752 | 27053/703/27756 | 37426 | 31846/1331 |
| expanded | 5706 | 0 | 5706 | 28199/717/28916 | 37965 | 32067/1110 |
| sham | 5706 | 6944 | 12650 | 28199/717/28916 | 37965 | 32067/1110 |
| learn | 5005 | 6944 | 11949 | 28716/730/29446 | 38043 | 32085/1092 |

Learn vs sham: 701 fewer checks, 78 additional forced correct, 530 additional answered at prospective .95, 13 additional wrong at that threshold. Stratified paired trajectory bootstrap 95% percentile intervals: labels/trajectory [-4.1354,-3.1354]; coverage [0.0078125,0.0174099]; forced accuracy [0.00028875,0.0038580]; wrong/all [-0.00016879,0.00074749]. Wrong-rate change inconclusive; no noninferiority margin. Stable sequence 576 blocks, zero calibration requests/admissions. 207360 total predictions across arms, not independent observations.

Learn vs adaptive: +8197 total labels and +617 forced correct; learn vs expanded: +6243 total labels, +78 forced correct. No end-to-end amortization versus expanded under this short horizon. Matched sham deliberately pays for evidence it cannot retain, so it isolates archive value conditional on the learned arm's acquisitions but is not an efficient deployment baseline. Source regime alarms are not exact source identification. Synthetic independent trusted labels and supplied structural competence remain limitations.

Next M7.3: test amortization in longer recurring, stable and continually novel conditions before BDR persistence; use the same expanded/no-archive and adaptive baseline without calibration, measure cumulative and late-block cost/accuracy. Do not promote to default or claim general intelligence.
