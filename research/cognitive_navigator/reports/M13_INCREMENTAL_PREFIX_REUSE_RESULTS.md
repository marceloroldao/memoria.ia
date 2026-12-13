# M13.9 — Incremental prefix reuse results

Verified [CI 49159814840](https://github.com/marceloroldao/memoria.ia/actions/runs/49159814840), discovery job 151225817878 and isolated gate 49159814793 passed. Head e8e690c44c29456e42923ef4b8e8f142f4906f17. 48 cases, 576 updates, exact capped packet and independent complete-proof parity 576/576; 96 rejected invalid streams, 212 partial packets. Zero model calls.

| regime | restart forward | region forward | prefix forward | prefix reuse | prefix restart | full projection input rows | incremental input rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| irrelevant |7488|576|576|144|0|14352|992|
| sparse |7616|2928|2672|100|44|14352|1372|
| frequent |7836|7836|5584|40|104|14352|2336|
| late |7416|7416|1528|120|24|14352|2168|
| total |30356|18756|10360|404|172|57408|6868|

Forward reduction 65.87% vs restart; 44.76% vs region. Projection input row reduction 88.04% vs global. Prefix list reads16744, changed-subject checks852, edge equality comparisons180, subject refreshes2952, visible appends4184, validation events1152. Region dependency scans26164 and delta checks1152; baseline adjacency edges46604, region28444. Counts are not equal CPU units; no net timing or deployment claim. In 32 updates a reused exact prefix led to changed final endpoint/proof sets; independent reference verified all. No natural-language extraction or learned rule selection. Fixed goal, cutoff, opaque IDs, complete trusted append feed. No stable core changes.

Next M13.10P: test durable atomic storage of the prefix cursor together with consulted subject set, ordered observations and snapshot identity using existing native StateStore. Reconstruct per-subject projection on reopen, validate structural state against trusted snapshot, apply deltas and compare exact prefix/full proof parity. Charge payload size and rebuild work separately; this is correctness of durable state, not efficient incremental persistence or adversarial authentication.
