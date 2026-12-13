# M13.4 — Admissible route pruning results

Verified [CI 49149697047](https://github.com/marceloroldao/memoria.ia/actions/runs/49149697047), job 151193515098 and isolated structural gate 49149697013 passed. Head 234cec1359b155be60c5ad5c791a956c306933c9. 144 synthetic cases, 12280 premise occurrences, 440 final proofs, 1688 witness occurrences, zero provider calls. Both arms exhaustive proof parity and zero unsafe certifications.

| metric | plain | pruned |
|---|---:|---:|
| forward inspections |19576|3312|
| adjacency scan |10360|10360|
| reverse scan |0|10360|
| reverse steps |0|1248|
| total counted work |29936|25280|
| completed at budget256 |128|144|
| preparation ns |3596209|10113812|
| query ns |12947153|3250155|

Forward inspections reduced 83.08%; total counted work reduced 15.55% including reverse preparation. At budget16 plain certified32 cases (24 early ambiguity), pruned88 (16 early ambiguity); no unsafe certificates. Early ambiguity now exercised. Per family total work plain -> pruned: cycle3568->4400; early_ambiguity2976->3952; productive3520->6400; shared_dead14064->3592; sparse2928->3736; unreachable2880->3200. Net savings concentrated in shared dead routes; total counted work increases in five of six families. Do not claim unconditional optimization. Timing summed on CI excludes shared projection and other costs; not deployment latency. Explicit oracle premises and frozen allowed relations; graph optimization, not learned cognition. Keep pruning optional; future selection must account for preparation and amortization. Separate M13.4P native persistence test initially failed at import, corrected independently; no persistence inference from pruning.
