# M13.14P — Native materialized basis results

Verified [CI 49174349763](https://github.com/marceloroldao/memoria.ia/actions/runs/49174349763), native job 151272282942 and isolated gate 49174349525 passed. Head c6d574ea1c7ca94b45acd73ec0efaff57165c440. 16 cases,192 updates,208 exact projections/conflicts/capped packets/complete independent proof sets/archives/idempotent retries;64 negative checks;24 conflicted snapshots. Zero provider calls.

| regime | full rows | compact rows | full reconstruction ns | compact ns |
|---|---:|---:|---:|---:|
| stable |4992|4264|69030648|70004749|
| historical |19552|3640|235438545|63348829|
| conflict |12272|4012|145713384|73153312|
| mixed |12272|4024|143892151|68582037|
| all |49088|15940|594074728|275088927|

53.69% lower summed reconstruction/projection time, 67.53% fewer input rows. Stable regime slightly slower. Fixed measurement order, excludes native open/DFS, descriptive not deployment benchmark. Archive values607280 bytes, basis values2684946, heads60290, closed WAL3384180 bytes. Writer scanned45120 prior archive rows; save time1288.966ms, including one large mixed-regime timing contribution. No archive-only physical control. Rewrites whole materialized basis; no DFS cursor in this format. Fixed cutoff and trusted writer. No core changes.

Next M13.15P: compare same fixtures with per-slot durable updates, manifest of slot hashes and persistent exact observation ID lookup. Avoid reading full archive for append, retain immutable chunks, atomic update of all keys. Charge all manifest, ID index, key/value, WAL and read/write costs; no assumption that extra keys improve storage or latency.
