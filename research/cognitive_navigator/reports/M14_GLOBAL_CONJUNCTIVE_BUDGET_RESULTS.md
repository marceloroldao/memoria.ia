# M14.1 — Global conjunctive budget results

Verified [CI 49183988461](https://github.com/marceloroldao/memoria.ia/actions/runs/49183988461), discovery job151303220313 and isolated gate49183988341 passed. Head f4519369120b4743f048bede5294c0e066474d30. 112 cases,560 checkpoints per arm,336 exact final evaluations,1680 safe checkpoints, zero model calls. All arms exhaustive forward14688.

| arm | first certificate edges | early cases | certified at16 | certified at64 | first certificate path visits | total certificate path visits | scheduler checks |
|---|---:|---:|---:|---:|---:|---:|---:|
| sequential |11103|42|34|34|22686|31457|24588|
| round robin |8174|64|48|64|22648|39952|27591|
| smallest first |7920|64|64|64|22440|40264|30528|

Smallest-first -28.67% first-certificate inspections vs sequential, -46.08% vs exhaustive; not end-to-end latency gain. Each arm performs15360 certificate checks and34848 obligation visits. Smallest-first needs256 degree reads. Family first certificate edges sequential/round robin/smallest: empty_small960/184/96, disjoint_small1053/372/240, early_ambiguity1488/192/192, early_unique354/178/144; late_shared1824, symmetric3456, triple1968 unchanged. Certification of outcome is distinct from complete proof enumeration. Fixed typed contract and synthetic asymmetric workloads. No stable core changes.

Next M14.2: incremental certificate state, updating endpoint counts only on newly discovered endpoints and upper bound only when an obligation exhausts; compare every advance and budget checkpoint to full certificate recomputation. Include dense multi-witness and early ambiguity cases, charge update/intersection work and memory. No change to search order or proof semantics.
