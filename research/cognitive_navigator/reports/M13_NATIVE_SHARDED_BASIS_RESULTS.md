# M13.15P — Native per-slot materialization results

Verified [CI 49176405364](https://github.com/marceloroldao/memoria.ia/actions/runs/49176405364), native job 151278829244 and isolated gate 49176405230 passed. Head a5e5dab1ef174a1f3290335a0aa1e1625ec5bfbe. 16 matched cases, 192 updates, 208 exact checkpoints/archives/independent proofs/duplicate checks, 64 negative checks, 24 conflicted snapshots, zero provider calls.

| metric | whole | sharded |
|---|---:|---:|
| materialization payload bytes |2684946|283062|
| all value bytes |3352516|2430274|
| key bytes |20224|508152|
| native operations |624|5736|
| closed WAL bytes |3384180|2995874|
| save ns |365784598|212702327|
| recovery ns |208643955|393167338|

Sharded manifest1322850 bytes, ID index156792 bytes,3968 ID lookups,212 slot reads,1144 slot writes. Whole arm scans45120 prior archive rows, eliminated by addressed ID index. Materialization payload reduction89.46%, values27.51%, WAL11.47%, measured save41.85%; recovery increases88.44%. Fixed arm order, descriptive measurements exclude native open/DFS; no total disk or deployment latency claim. Manifest rewrites remain substantial; per-slot key and lookup overhead. Trusted writer, fixed cutoff, no DFS cursor or new-format crash audit.

Next M13.16P: fixed deterministic bucket partition of latest slots, with persistent ID lookup and small digest manifest. Compare whole, per-slot, and bucket counts 4/16/64 on matched fixtures; charge all costs including initial writes and bucket read amplification. Do not assume optimum or universal gain.
