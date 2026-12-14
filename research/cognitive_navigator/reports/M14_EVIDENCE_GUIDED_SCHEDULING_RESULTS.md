# M14.3 — Evidence-guided scheduling results

Verified [CI 49188301128](https://github.com/marceloroldao/memoria.ia/actions/runs/49188301128), discovery job151317155766 and isolated gate49188301013 passed. Head127a50956a49056d5f50b49c4a7eb919b32d91c7. 176 cases,704 exact final evaluations,3520 checkpoints,97280 exact certificate comparisons,zero unsafe outcomes/provider calls.

| arm | first certificate edges | early cases | first scheduler checks | candidate visits |
|---|---:|---:|---:|---:|
| sequential |18126|91|26119|0|
| round robin |11211|112|17136|0|
| smallest first |13024|128|22416|0|
| evidence guided |12000|128|27888|27152|

All arms23264 exhaustive edges. Guided -33.80% vs sequential, +7.04% vs RR. Guided fails to beat RR overall and adds substantial membership/scheduler work. Deceptive_missing first certificate edges guided1168 vs RR184; empty_small guided96 vs RR186; dense ambiguity both288. Symmetric guided13440 candidate visits without any forward reduction. No total latency claim.

Next M14.4: compare bounded-lead scheduling and cached candidate scores to existing schedules on fresh seeds and additional misleading-candidate fixtures. No policy retuning on test. Fixed lead bound8 selected experimentally. Cache keyed by witness/exhaustion changes, count rebuilds and membership probes. Preserve exact outcome and proof semantics; do not assume superiority.
