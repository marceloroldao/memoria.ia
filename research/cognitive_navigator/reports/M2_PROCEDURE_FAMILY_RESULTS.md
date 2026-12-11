# Multi-example procedure family — measured results

Corrected implementation 721be2982f2828c3a601ea723f0458b15ca908e3; native BDR pinned v1.2.0 RC4. Successful run https://github.com/marceloroldao/memoria.ia/actions/runs/48722837993. Two dedicated tests passed. First run 48722700034 failed compilation due to ambiguous bridge candidates; corrected by explicit supervised bridge labels during synthetic training, validated against actual structural candidate bridges. No change to holdout corpus, masks, scoring, or replay. Original live experience plus two supervised synthetic experiences; no new LLM calls.

| Training examples | Serialized family bytes | Correct / 8 | Wrong accepted |
|---:|---:|---:|---:|
| 1 | 451 | 1/8 | 0 |
| 2 | 571 | 4/8 | 0 |
| 3 | 620 | 8/8 | 0 |

All five previously unseen full combinations resolved after third example; every positive used six operations, including 10000-observation case in 0.571 ms (excludes memory construction and program reload). All 24 positive-suite attempts across three training levels yielded 13 correct, 11 abstentions, zero wrong accepted. Final family 620 serialized bytes, six local templates, eight combinations. Five negative cases passed: missing, wrong entity, negation, unseen paraphrase abstained, competing learned terminal patterns reported conflict. Read-only logical invariance verified. No claim of universal conflict detection: contradictions in unseen lexical patterns can be missed. Exact question signature and locally observed templates required; same-domain combinatorial coverage, not semantic generalization, arbitrary transfer or self-supervised acquisition. All holdout entity values new; all local templates individually seen. Small constructed test, not population accuracy. Native regression: 2026-12-11T05:43:52.2767537Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T05:44:24.8984655Z 67 passed in 13.41s
2026-12-11T05:44:24.9313154Z 	Maximum resident set size (kbytes): 86404

Core and RC4 unchanged. Next: explicit multi-procedure routing and validation of question variants, separate experiments for semantic transfer; avoid unvalidated synonym expansion. Evaluate mixed valid/unknown contradictory witnesses before automatic admission.
