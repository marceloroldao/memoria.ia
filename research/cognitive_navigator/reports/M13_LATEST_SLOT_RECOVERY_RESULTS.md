# M13.13 — Compact latest-slot recovery results

Verified [CI 49173134481](https://github.com/marceloroldao/memoria.ia/actions/runs/49173134481), discovery job 151268365566 and structural gate 49173134411 passed. Head 03f09d3f77f08e3eade66c3159b04a0e5f1edc81. 32 cases, 384 updates, 416 exact active projections, conflict reports, capped packets and independent complete proof sets. 48 conflicted snapshots, eight active-only negative controls exposed loss of suppressed witnesses, zero provider calls. Final archives retain7936 rows.

| regime | full rebuild rows | basis rows | full bytes | basis bytes |
|---|---:|---:|---:|---:|
| stable |9984|8528|1315496|1427036|
| historical |39104|7280|5633576|1216020|
| conflict |24544|8024|3475784|1358640|
| mixed |24544|8048|3478016|1368196|
| total |98176|31880|13902872|5369892|

67.53% fewer reconstruction input rows, 61.38% fewer serialized bytes in aggregate; 91992 full visible rows. Stable regime basis metadata increases bytes despite filtering foreign rows. These are in-memory recovery representation counts, not physical disk or measured runtime gains. Fixed cutoff, canonical opaque identifiers, latest-epoch slots with all duplicate/conflicting witnesses, append-only explicit observations. Full archive preserved. No core changes.

Next M13.14P: native atomic archive chunks and materialized basis, compare fast basis-only projection recovery to full archive reconstruction after reopen, include all write-side validation and materialization costs. This stage isolates projection recovery; durable DFS cursor integration is separate.
