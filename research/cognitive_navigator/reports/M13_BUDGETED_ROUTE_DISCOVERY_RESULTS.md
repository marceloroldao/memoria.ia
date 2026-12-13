# M13.3 — Budgeted route discovery results

Initial CI 49149200117 failed because the experimental witness audit requested 512 calls, beyond the existing 256-call limit. Correction cdc7f3f332e7127f3899a3bb1a690b27bdd76851 preserves the exploration protocol, enforces the cap. Verified rerun [49149521365](https://github.com/marceloroldao/memoria.ia/actions/runs/49149521365), job 151192949754 success. 144 cases, 10952 premise occurrences, 720 matched checkpoints per method, 392 final proofs, 1568 distinct-per-case proof witnesses, zero provider calls. Exact fresh/restarted packet parity, independent reference proof equality at exhaustion, insertion-order shuffle audit and read-only checks passed.

| cumulative budget | complete | incomplete outcome | inspected resume | cumulative restart inspected | naive partial classification errors | unsafe certified |
|---:|---:|---:|---:|---:|---:|---:|
|4|0|144|576|576|48|0|
|16|16|128|2304|2880|40|0|
|64|96|48|6448|9328|16|0|
|256|144|0|8392|17720|0|0|
|1024|144|0|8392|26112|0|0|

67.86% fewer cumulative inspections on the prescribed five-checkpoint schedule; 52.64% fewer through budget256, where all cases complete. The last checkpoint is redundant and a production restart policy that stops on completion would cost less. Resume vs fresh-restart timing 4.191ms vs16.567ms summed, but fresh builds adjacency each time and resume initial build1.587ms is separate; no deployment timing claim. Projection14.218ms shared. This is in-memory cursor reuse, not persistent or concurrent operation. Budget applies only to forward edge inspections. All ambiguity certifications in these fixtures happened at exhaustion; early ambiguity on incomplete frontier has not yet been exercised. No stable core/BDR changes.

Next: test admissible reverse reachability pruning and account for preprocessing costs separately, with same graph/goal and exhaustive proof parity. Include new fixtures where terminals occur early but unresolved branches remain, as well as high dead-end fraction and high productive fraction. A negative total-work result must be retained. This is graph optimization, not learned cognition.
