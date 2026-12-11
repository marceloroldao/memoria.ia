# Scale pilot — partial results (cancelled)
Run https://github.com/marceloroldao/memoria.ia/actions/runs/48713553467. Native BDR; two completed sizes, no 10000 result. GitHub job conclusion cancelled. Do not infer exact cancellation cause from status alone.

| N | MCN exact and evidence | BM25 exact and evidence | Full history | Ingest ms | Disk file bytes |
|---|---|---|---|---:|---:|
| 100 | FAIL (2/3 retrieved) | FAIL (2/3 retrieved; exact=false) | PASS | 4781.50 | 29295953 |
| 1000 | FAIL (2/3 retrieved) | FAIL (2/3 retrieved; exact=true) | context_cap_exceeded | 545950.43 | 292784969 |

Both MCN answers wrong despite exact quote containment; gate checks quote containment not entailment. Prior successful three-hop cases had fewer lexical distractors. Need improve relevance, explicit missing-link detection and abstention, not optimize incorrect answers. Raw ingest 4.78s -> 545.95s; file sizes ~29.3MB -> 292.8MB; logical text 7136 -> 72359 bytes. Disk file size not allocated physical bytes; includes native store overhead. Likely per-record open/add/close and/or persistence cost, not isolated causal proof. Profile before changing core. No full-scale superiority or O(1) evidence. Separate next experiment persists postings as one blob, avoids raw-ingest bottleneck but does not solve it. No new paid calls. Previous postings native regression 41 passed, no skips.