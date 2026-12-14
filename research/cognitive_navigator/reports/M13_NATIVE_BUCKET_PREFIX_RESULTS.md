# M13.19P — Integrated compact prefix results

Verified [CI 49181312673](https://github.com/marceloroldao/memoria.ia/actions/runs/49181312673), native job151294621985 and isolated gate49181312526 passed. Head 6ece06d5489549f7ca8fbfab2e422be04d65c3e3. 16 cases,192 updates,208 exact checkpoints/archives/proofs/idempotent retries,80 negative checks,104 partial packets, zero provider calls.

| regime | full restart inspections | integrated inspections | reuse | restart | full rebuild rows | compact rows |
|---|---:|---:|---:|---:|---:|---:|
| conflict |2180|1342|20|28|12272|4012|
| historical |2184|168|48|0|19552|3640|
| mixed |2220|684|36|12|12272|4024|
| stable |2340|2340|0|48|4992|4264|
| total |8924|4534|104|88|49088|15940|

Forward reduction49.19%; recovery input row reduction67.53%. Cursor payload338464 bytes, all values1913649, keys415805, closed WAL2382429,5239 native operations. Plan input rows15940; summed save961.456ms and recover345.365ms, descriptive only, no matched end-to-end timing control. Writer reconstructs compact basis and compares consulted adjacency lists. Stable same-epoch additional witnesses force restarts. Fixed cutoff, fixed goal, trusted single writer,16 buckets. No production/AGI claim or stable core changes.

Next M13.20P: isolated process termination and copied-WAL truncation on the integrated format, with exact physical key/value visibility for the archive, ID index, buckets, manifest, cursor and head. Compare against continuous committed reference, retry and independently verify complete proofs.
