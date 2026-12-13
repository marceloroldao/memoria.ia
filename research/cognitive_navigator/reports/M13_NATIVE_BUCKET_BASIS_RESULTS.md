# M13.16P — Native bucket materialization results

Verified [CI 49178605244](https://github.com/marceloroldao/memoria.ia/actions/runs/49178605244), native job 151285847143 and structural gate 49178605138 passed. Head b40fde7cf521eef205d6b611c7be321a64e7848d. Five matched arms, 16 fixtures each, 1040 exact checkpoints/archives/proof sets/idempotent duplicates, 960 update evaluations, 320 negative controls; 24 conflicted snapshots per arm. Zero provider calls.

| arm | value bytes | key bytes | WAL bytes | operations | save ns | recovery ns | recovery record reads |
|---|---:|---:|---:|---:|---:|---:|---:|
| whole |3352516|20224|3384180|624|546549593|305553735|208|
| bucket4 |1879204|402736|2331540|4864|427982589|440094319|832|
| bucket16 |1552079|408722|2011904|5031|421837246|510750353|2929|
| bucket64 |1690038|419806|2163674|5334|380738089|628124255|7154|
| slot |2430274|508152|2995874|5736|345591471|686428370|12832|

Bucket16 minimizes aggregate WAL (-40.55% vs whole); bucket4 minimizes WAL in historical regime (548450 vs585365 for bucket16). Whole fastest observed recovery, slot fastest observed save. Descriptive summed timings, fixed arm order, exclude DB open/DFS; no deployment guarantee. No universal optimal partition. All fixed cutoff, opaque IDs, append-only trusted single writer; no new format crash recovery or DFS integration.

Next M13.17P: prospective disjoint calibration and evaluation seeds, choose a layout once per new run using only initial observable structural characteristics and a declared synthetic cost profile. Compare to fixed calibration-selected layout, all fixed arms and hindsight oracle on evaluation. Report regret and negative generalization results without retuning. Calibration is paid experimental work; no live layout migration or autonomous goal discovery.
