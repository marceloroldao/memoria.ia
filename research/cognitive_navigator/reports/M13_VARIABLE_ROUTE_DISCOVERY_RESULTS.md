# M13.2 — Variable route discovery results

Verified [CI 49147210854](https://github.com/marceloroldao/memoria.ia/actions/runs/49147210854), job 151185580739 and isolated structural gate 49147210686 passed. Head 2818a1ac955d70990cbe4b35fbba93024c4a52ad. 240 cases, 15 families, 7552 premise occurrences, 720 outputs, zero provider calls, history/snapshot/digest and raw witness checks passed.

| arm | exact status /240 | exact endpoints /240 | exact proofs /240 | invalid proofs | proofs |
|---|---:|---:|---:|---:|---:|
| untyped_transit |224|224|224|16|224|
| typed |240|240|240|0|208|
| reference |240|240|240|0|208|

Typed/reference: 144 unique,16 ambiguous,80 unresolved. Untyped accepted 16 wrong-transit shortcuts. Terminal stop, cycle handling, variable route length, conflict suppression and historical cutoffs passed. Typed inspected 1104 edges; untyped1120. Typed query 1.750ms summed, shared active projection12.656ms, independent reference16.775ms including projection. Not an indexed or deployment latency comparison. Oracle premises and explicitly supplied admissible transit predicates/terminal predicate; no goal semantics learned. No stable core/BDR changes.

Next M13.3: bound edge inspection on branching graphs, distinguish incomplete exploration from certified unique/unresolved answers, and allow early certified ambiguity only when two distinct valid endpoints have been witnessed. Compare fixed DFS, resumable exploration, and exhaustive reference. Explicit operation budgets apply after graph projection/index construction; do not claim global resource bounds.
