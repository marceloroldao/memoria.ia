# M9.5 — Same-witness attribution results

Verified [CI 49005693950](https://github.com/marceloroldao/memoria.ia/actions/runs/49005693950), job 150732619667, structural gate 49005693856 passed. Head b99971e4189048e760aee4c88a5bbdf4b7b57c86. Native BDR RC4; 48 donors, 2352 durable checkpoints, 13 admissions, 12 unique candidates, 589 reused witnesses. 96 target sessions, 4608 blocks, 110592 held-out queries per arm, 774144 scored predictions including counterfactuals. Zero extra replay labels, target admissions or provider calls.

| arm | checks | forced correct | answered .95 | wrong .95 | Brier sum |
|---|---:|---:|---:|---:|---:|
| empty | 19366 | 94745 | 59753 | 2749 | 12477.3122 |
| autonomous | 19610 | 94816 | 57971 | 2636 | 12283.8855 |
| auto_replay | 19610 | 94803 | 58056 | 2646 | 12399.9527 |
| auto_on_empty | 19366 | 94751 | 58980 | 2684 | 12372.0705 |
| validated | 19456 | 94799 | 59123 | 2692 | 12386.2052 |
| validated_replay | 19456 | 94794 | 59126 | 2692 | 12428.6086 |
| validated_on_empty | 19366 | 94784 | 59514 | 2725 | 12429.8889 |

Autonomous total +71 forced correct = +58 witness-path contribution +13 same-trace model contribution. Validated +54 = +49 +5. This is arithmetic conditional attribution, not longitudinal mediation. Autonomous vs own replay forced accuracy interval [-.00009042,.00029862], Brier [-.00147256,-.00057743]; validated vs own replay forced [-.00003617,.00012659], Brier [-.00060252,-.00019173]. Validated_on_empty vs empty +39 forced correct at identical trace budget, interval [.00004521,.00070530]; Brier [-.00073238,-.00017149]; coverage [-.00286662,-.00149174]. Auto_on_empty vs empty +6 forced, interval spans zero. Counterfactuals depend on original routing history and are not independently deployable policies; no additional checks in replay but original routing cost is not eliminated. Negative transfer remains possible. Only one donor library, small seed clusters, conditional descriptive intervals, no multiplicity correction, no equal-coverage claim or general skill claim. All synthetic. No stable core/BDR changes.

Decision: freeze M7–M9 experimental mechanisms. Before further optimization, inspect actual MCN long-context research and establish external-validity gate; do not conflate source-channel inference with natural-language navigation.
