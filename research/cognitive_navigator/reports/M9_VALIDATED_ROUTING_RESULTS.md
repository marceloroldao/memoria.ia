# M9.4 — Validated routing results

Verified [CI 49004060316](https://github.com/marceloroldao/memoria.ia/actions/runs/49004060316), job 150727350352, structural gate 49004060263 passed. Head 5c381321961742172b90d2170f67a9e13dbb57fe. Native BDR RC4; 48 donors, 2352 checkpoints, 17 admissions and unique candidates, 537 reused source witnesses; 96 targets, 4608 blocks, 110592 heldout predictions/arm, 442368 total. Zero extra selection labels, target admissions or provider calls.

| arm | checks | forced correct | guarded answered | guarded wrong | raw answered | raw wrong | active | CPU seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| empty | 18877 | 94613 | 60389 | 2825 | 60389 | 2825 | 0 | 61.860 |
| autonomous | 19228 | 94766 | 57988 | 2686 | 61171 | 2842 | 1595 | 72.520 |
| validated | 18912 | 94693 | 59372 | 2759 | 60596 | 2794 | 380 | 64.949 |
| family_restricted | 19162 | 94773 | 57843 | 2633 | 60943 | 2754 | 1278 | 70.405 |

Validated vs autonomous: -316 checks, -73 forced correct, +1384 guarded answers, +73 guarded wrong, -1215 activations (-76.18%), -10.44% CPU. Paired descriptive intervals forced accuracy [-.001194,-.00001808], checks/trajectory [-4.88568,-1.89583], coverage [.009512,.015824], wrong/all [-.0002534,.0016276], Brier [.0003762,.0016503]. Validated vs empty: +35 checks, +80 forced correct, -1017 guarded answers, -66 guarded wrong. Intervals forced accuracy [.00028935,.00114837], checks/trajectory [-.36458,1.09401], coverage [-.0135819,-.00569639], wrong/all [-.00099487,-.00014468], selective risk [-.00091930,.00036532]. No equal-coverage comparison or noninferiority claim.

Family forced correct empty/autonomous/validated: original 31692/31689/31696; independent 31706/31691/31704; bursty 31215/31386/31293. Independent validated vs autonomous interval [.00002713,.00073242]; original interval spans zero; bursty validated loses benefit [-.0041775,-.0006239] vs autonomous, still improves vs empty [.00092231,.00333659]. No established universal prevention of negative transfer. Validated 79 cross-family activations, 277 replays, 533 switches. CPU includes routing/inference/guard, excludes storage and real witness latency; fixed order CI. Single donor library, conditional exploratory clustered intervals, no multiplicity correction. More direct verification can contribute to improved accuracy; attribution to archive reuse alone remains unresolved.

Next: freeze M9.3/M9.4 policies. Before advancing to general skills, isolate the effect of the activated archive from the effect of different verification choices using same-witness counterfactual replay. Also review actual conversational navigator benchmarks to plan a separate external-validity gate. No production or BDR repo changes.
