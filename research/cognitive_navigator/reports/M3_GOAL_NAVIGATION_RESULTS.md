# M3 goal navigation — first live results

Implementation 1aa8398cf5ce74d4412a6880e20e6cc24254a0b4; native BDR RC4. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48764340344 succeeded, two unit tests passed. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48764339360 native 113 passed, 12.14 s, peak 87768 KiB; structural 34 passed/1 skipped, MCN 76 passed/32 skipped without native binding. Suites overlap. Success of workflow is not success of model accuracy.

Eight synthetic Portuguese goals on 1000 observations, randomized labels/values, actual R6/R7/R8 and original raw witness checks. Host oracle-coordinate control 8/8; live model 2/8, six empty final selections. No incorrect packet accepted in this small fixture, but 75% task failure. Host control receives oracle coordinates and does not parse natural language; not a fair end-to-end language baseline. All logical memory invariants passed, no admissions. Model gpt-6.1-terra, 17 calls, 7126 input + 335 output = 7461 total tokens, complete usage. Provider calls used existing authorized API credits; no price calculation. 

| Goal | Host ms | Model outcome | Calls | Model elapsed ms | Tool trace |
|---|---:|---|---:|---:|---|
| identity | 0.508 | abstained | 2 | 3847.613 | identity_at {"entity":"equip1823f392","sequence":20} |
| historical_property | 1.243 | abstained | 2 | 2710.683 | property_at {"entity":"equip1823f392","property":"código","sequence":10} |
| relative_revision | 1.632 | PASS | 3 | 2925.316 | timeline {"registry":"property"}; property_at {"entity":"equip1823f392","property":"codigo","sequence":30} |
| compare | 2.084 | abstained | 2 | 2089.364 | property_at {"entity":"equip1823f392","property":"codigo","sequence":10} |
| retired_identity | 0.723 | PASS | 2 | 3230.447 | identity_at {"entity":"equip1823f392","sequence":40} |
| uncertain_property | 1.085 | abstained | 2 | 2601.228 | property_at {"entity":"equip1823f392","property":"codigo","sequence":40} |
| other_domain | 1.406 | abstained | 2 | 2498.319 | property_at {"entity":"sensor49d17855","property":"modelo","sequence":40} |
| missing | 1.118 | abstained | 2 | 1960.948 | property_at {"entity":"sensor49d17855","property":"peso","sequence":40} |

Relative revision: model correctly selected timeline(property), discovered [10,30,40], invoked property_at at 30, preserved conflict. Retired identity: correctly selected identity_at at 40 and returned the unresolved packet with retained uncertainty. Six failed goals ended with empty final list. In five of those, the first property/identity call matched an oracle coordinate (including first of two comparison coordinates); model abandoned the delivered packet instead of selecting it or continuing comparison. Historical property used accented 'código' instead of registered 'codigo', demonstrating exact-token mismatch; no automatic semantic synonym or accent folding. Across all eight tasks the first tool call was the appropriate operation; in seven the initial arguments matched the expected initial investigation (relative revision timeline is an intended intermediate call). Model decisions to abstain are observable actions, not evidence of private reasoning or causality. Prompt's 'if unable to resolve' may conflate legitimate unresolved packet with failure to execute goal; hypothesis-not-truth wording may also contribute. These are hypotheses, not established causes.

Next: controlled ablation on identical fixtures of explicit packet-selection contract (a valid unresolved/conflict packet is a valid answer to the goal; hypotheses are reportable as hypotheses), multi-goal completion, and exact property vocabulary discovery via read-only tool rather than global accent folding. Compare original and revised prompts under same budgets and model, retain independent coordinate oracle and count wrong selections, premature abstention, repeated/extra calls. Consider deterministic exact-query parser as a separate real language baseline, not oracle control. Do not learn failed procedures or automatically admit facts. Paid workflow restored to manual-only trigger. Core/RC4 unchanged. 

