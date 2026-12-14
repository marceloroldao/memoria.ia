# M14.2 — Incremental conjunction certificate results

Verified [CI 49184434773](https://github.com/marceloroldao/memoria.ia/actions/runs/49184434773), discovery job151304646950 and isolated gate49184434745 passed. Head 8567e162df260dc52a58150be97dad709b105cf9. 144 cases, three schedules,2160 exact budget checkpoints,432 exact final factor sets,64800 exact per-advance/checkpoint certificate comparisons, zero unsafe outcomes/provider calls.

| arm | baseline path visits | proof events | intersection visits | endpoint updates | repeat endpoints | first certificate edges | early cases |
|---|---:|---:|---:|---:|---:|---:|---:|
| sequential |247031|2416|518|544|1872|16122|71|
| round robin |253136|2416|480|544|1872|9755|96|
| smallest first |255832|2416|480|544|1872|10656|96|

Aggregate755999 baseline path visits vs8726 proof events plus intersection visits (-98.85% in these counted categories, not equivalent CPU units). Each arm21600 queries,53568 baseline obligation visits,352 exhaustions,20736 full forward inspections; sum of per-case peak logical entries1520 per arm. Upper membership checks4509/5368/6504; scheduler checks35811/37914/45216. Explorer packet construction still scans proof sets; no total runtime claim. Round robin minimizes aggregate first certificate inspections (-39.49% vs sequential); smallest-first remains better for empty_small,disjoint_small,early_unique. Dense ambiguity first inspections sequential2418,RR288,smallest1392. Fixed snapshot, explicit goals, synthetic fixtures. No stable core changes.

Next M14.3: compare evidence-guided dynamic scheduling to the three fixed schedules on fresh seeds, include deceptive low-root-degree cases. Use current witnessed candidates and exhausted upper bound only. Charge candidate membership scans and scheduling checks, report first-certificate and full-proof parity; no learning or oracle access in decision rule.
