# M13.8 — Cached append-stream dependency results

Verified [CI 49157146487](https://github.com/marceloroldao/memoria.ia/actions/runs/49157146487), discovery job 151217230314 and isolated gate 49157146346 passed. Head 233e33e04ee7d8f68357b998344231e5a275d4bb. 36 cases, 432 two-event updates, exact capped packets and independent final proof parity at every update. 240 reused,192 restarted,72 negative feed checks passed; 164 partial and268 completed packets;48 changed endpoint sets,72 changed proof sets. Zero model calls.

| regime | baseline forward | policy forward | baseline adjacency edges | policy adjacency edges | dependency scans | dependency nodes | delta checks |
|---|---:|---:|---:|---:|---:|---:|---:|
| irrelevant |7488|576|11696|800|800|492|288|
| sparse |7616|2928|11744|4480|4072|2508|288|
| frequent |7836|7836|11936|11936|11000|6684|288|
| all |22940|11340|35376|17216|15872|9684|864|

Forward reduction 50.57%, adjacency construction edge reduction 51.33%. Also initial ID index2880 and validation events864. No aggregate CPU or timing conclusion: heterogeneous counts and fresh projection are not charged as full end-to-end cost. Frequent regime adds overhead without saving forward work; irrelevant and sparse regimes support further study. No durable stream or BDR dependency persistence, fixed cutoff and trusted append feed only.

Next M13.9: per-subject active adjacency projection using existing EvidenceCore, refresh only subjects with visible additions, track exactly which outgoing lists the capped deterministic explorer consulted (including empty lists and budget-boundary reads). Reuse cursor only if none of those lists changed; update unvisited adjacency so further exploration sees new facts. Compare exact capped trace state and full future proof sets against fresh global projection and independent relational reference. This is a tighter sufficient prefix certificate, not autonomous rule learning. Include late changes to unvisited reachable branches, record projection input work and dependency costs; no stable core/BDR changes.
