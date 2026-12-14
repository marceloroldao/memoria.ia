# M14.4 — Bounded evidence scheduling results

Verified [CI 49189246268](https://github.com/marceloroldao/memoria.ia/actions/runs/49189246268), discovery job151320243108 and isolated gate49189246181 passed. Head556f44d9c0d51f3c1fa643635984d5deffb409ce. 208 cases, six arms,6240 checkpoints,1248 exact final evaluations,162048 exact certificate comparisons,zero unsafe outcomes/provider calls.

| arm | first certificate edges | early cases | first scheduler checks | candidate probes |
|---|---:|---:|---:|---:|
| sequential |20127|95|29721|0|
| round robin |13700|112|21725|0|
| smallest first |15520|128|27216|0|
| evidence guided |14496|128|32880|35056|
| bounded guided |13696|112|31280|36176|
| bounded cached |13696|112|31280|5536|

All arms25760 exhaustive inspections. Cached/uncached bounded full traces identical in all208 cases. Cache probes -84.70%;18256 hits,2448 rebuilds,1696 invalidations,416 summed peak cache entries. Lead192 exclusions,23072 checks per bounded arm. Bounded improves deceptive_missing (1168 to304, RR180) but loses early certification on deceptive_degree (1200 to1264). Four edge advantage over RR overall is negligible, with extra scheduling and cache work; no claim of latency benefit. Freeze scheduling optimization, retain RR as simple reference and incremental certificate/cache as optional validated mechanisms. Fixed typed objectives, synthetic fixtures, no stable core changes.

Next M14.5: two-variable relational conjunction with separately witnessed path obligations and an explicit connecting relation. Test factorized pair bindings versus independent Cartesian reference and naive unfiltered product. No arbitrary logical entailment or natural-language decomposition claim.
